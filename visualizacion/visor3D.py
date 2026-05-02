# visor3D.py
import io
import time
import numpy as np
import pyvista as pv
import traceback
from contextlib import redirect_stdout, redirect_stderr

from visualizacion.rayos import clasificar_rayo, crear_mesh_lineas
from visualizacion.capas import Capa
from core.parser_shapely import parse_ewkt_shapely as parse_ewkt
from core.parser_cono import parsear_conos_keller_debug  


class Visor3D:
    def __init__(self, plotter, db_config=None):
        self.plotter = plotter
        self.capas = []

        self.grid_actor = None
        self.grid_visible = False
        self.grid_bounds = None
        self.picking_enabled = False
        self.actor_info = {}
        self.info_callback = None

        self._actor_to_layer = {}
        self.inspection_enabled = False
        self._inspect_last_point = None
        self._inspect_count = 0
        self._inspect_points = []  
        self._inspect_segments = {} 
        self._inspect_extra_edges = {}  
        self._inspect_actors = []
        self._inspect_label_props = set()
        self.inspect_point_color = "white"
        self.inspect_line_color = "white"

        self.active_layer_index = None
        self.angle_mode_enabled = False
        self._angle_pending = []  
        self._angle_actors = []
        self._angles_by_layer = {}  
        self._angle_label_props = set()


        self.db_config = db_config or {}
        self.debug_3d = bool(self.db_config.get("debug_3d", False))
        self.performance_debug = bool(self.db_config.get("performance_debug", False))
        self.batch_size = int(self.db_config.get("batch_size_3d", 100))

        self.plotter.enable_mesh_picking(
            callback=self._callback_actor,
            left_clicking=False,
            show=False,
            show_message=False,
            use_actor=True
        )

    def _register_layer_actors(self, layer_index):
        if layer_index < 0 or layer_index >= len(self.capas):
            return
        capa = self.capas[layer_index]
        if capa.tipo == "LINESTRING":
            for actor in capa.actores.values():
                if actor:
                    self._actor_to_layer[actor] = layer_index
        else:
            if capa.actores:
                self._actor_to_layer[capa.actores] = layer_index

    def _find_layer_by_actor(self, actor):
        if actor in self._actor_to_layer:
            return self._actor_to_layer[actor]

        for idx, capa in enumerate(self.capas):
            if capa.tipo == "LINESTRING":
                if any(a is actor for a in capa.actores.values()):
                    self._actor_to_layer[actor] = idx
                    return idx
            else:
                if capa.actores is actor:
                    self._actor_to_layer[actor] = idx
                    return idx
        return None

    def set_active_layer(self, index):
        if index is None:
            self.active_layer_index = None
            return
        if index < 0 or index >= len(self.capas):
            self.active_layer_index = None
            return
        self.active_layer_index = int(index)


    def set_inspection_enabled(self, enabled: bool):
        enabled = bool(enabled)
        if enabled == self.inspection_enabled:
            return
        if enabled and self.angle_mode_enabled:
            self.set_angle_mode_enabled(False)

        self.plotter.disable_picking()
        if enabled:
            # Only point picking while inspecting. This avoids conflicts with other pickers.
            self.plotter.enable_point_picking(
                callback=self._callback_inspect_point,
                tolerance=0.008,
                left_clicking=True,
                show_message=False,
                show_point=False,
                clear_on_no_selection=False,
                use_picker=True,
            )
        else:
            # Restore actor info (right click) when exiting inspection mode.
            self.plotter.enable_mesh_picking(
                callback=self._callback_actor,
                left_clicking=False,
                show=False,
                show_message=False,
                use_actor=True
            )

        self.inspection_enabled = enabled
    def set_angle_mode_enabled(self, enabled: bool):
        enabled = bool(enabled)
        if enabled == self.angle_mode_enabled:
            return

        if enabled and self.inspection_enabled:
            self.set_inspection_enabled(False)

        self._angle_pending = []
        self.plotter.disable_picking()

        if enabled:
            self.plotter.enable_point_picking(
                callback=self._callback_angle_pick,
                tolerance=0.008,
                left_clicking=True,
                show_message=False,
                show_point=False,
                clear_on_no_selection=False,
                use_picker=True,
            )
        else:
            self.plotter.enable_mesh_picking(
                callback=self._callback_actor,
                left_clicking=False,
                show=False,
                show_message=False,
                use_actor=True
            )

        self.angle_mode_enabled = enabled

    def _layer_adjacency(self, layer_index):
        pts = self.get_inspection_points_for_layer(layer_index)
        segs = self.get_inspection_segments_for_layer(layer_index)
        n = len(pts)
        adj = {i: [] for i in range(n)}
        for i in range(max(0, n - 1)):
            if i < len(segs) and segs[i]:
                adj[i].append(i + 1)
                adj[i + 1].append(i)
        for e in self.get_inspection_extra_edges_for_layer(layer_index):
            if not e.get("enabled", True):
                continue
            a = int(e["a"])
            b = int(e["b"])
            if 0 <= a < n and 0 <= b < n:
                adj[a].append(b)
                adj[b].append(a)        
        return adj

    def _has_path(self, adj, start, goal):
        if start == goal:
            return True
        seen = set([start])
        stack = [start]
        while stack:
            cur = stack.pop()
            for nxt in adj.get(cur, []):
                if nxt == goal:
                    return True
                if nxt not in seen:
                    seen.add(nxt)
                    stack.append(nxt)
        return False

    def _nearest_existing_point_index(self, layer_index, pt):
        pts = self.get_inspection_points_for_layer(layer_index)
        if not pts:
            return None
        eps = self._inspection_eps()
        dists = [float(np.linalg.norm(np.array(p, dtype=float) - pt)) for p in pts]
        min_idx = int(np.argmin(dists))
        if dists[min_idx] <= eps:
            return min_idx
        return None

    def _callback_angle_pick(self, picked_point, picker=None):
        if picked_point is None:
            return

        if self.active_layer_index is None:
            self._log("ÁNGULO\nSelecciona una capa primero.")
            return

        pt = np.array(picked_point, dtype=float)
        layer = self.active_layer_index
        idx = self._nearest_existing_point_index(layer, pt)
        if idx is None:
            self._log("ÁNGULO\nNo hay un punto existente cerca del click.")
            return

        # Avoid duplicate consecutive selections
        if self._angle_pending and self._angle_pending[-1]["layer"] == layer and self._angle_pending[-1]["point_index"] == idx:
            return

        self._angle_pending.append({"layer": layer, "point_index": idx})
        if len(self._angle_pending) < 3:
            role = ["A", "B (vértice)", "C"][len(self._angle_pending) - 1]
            self._log(f"ÁNGULO\nSeleccionado {role}: P{idx + 1}")
            return

        a = self._angle_pending[0]["point_index"]
        b = self._angle_pending[1]["point_index"]
        c = self._angle_pending[2]["point_index"]
        self._angle_pending = []

        ok, msg = self.create_angle(layer, a, b, c)
        if not ok:
            self._log(f"ÁNGULO\n{msg}")
        else:
            self._log(f"ÁNGULO\n{msg}")

    def list_angles(self, layer_index):
        return list(self._angles_by_layer.get(layer_index, []))

    def delete_angle(self, layer_index, angle_index):
        """Elimina un ángulo específico de forma segura"""
        angles = self._angles_by_layer.get(layer_index, [])
        if angle_index < 0 or angle_index >= len(angles):
            return False
    
        angles.pop(angle_index)
        self._angles_by_layer[layer_index] = angles
        
        # Reconstruye visualización
        self._rebuild_angles_overlay()
        self.plotter.render()
        return True
 
    def _rebuild_angles_overlay(self):
        """Reconstruye ángulos con validación robusta de índices"""
        # Limpia actores de ángulos
        for actor in list(self._angle_actors):
            try:
                self.plotter.remove_actor(actor, render=False)
            except Exception:
                try:
                    actor.SetVisibility(False)
                except Exception:
                    pass
        self._angle_actors.clear()
    
        # Reconstruye cada ángulo
        for layer_index, angles in self._angles_by_layer.items():
            pts = self.get_inspection_points_for_layer(layer_index)
            n_pts = len(pts)
            
            if not pts:
                continue
            
            # Filtra ángulos inválidos en vivo
            valid_angles = []
            for ang in angles:
                a, b, c = ang["a"], ang["b"], ang["c"]
                
                # ✅ VALIDACIÓN: Si índices fuera de rango, salta
                if not (0 <= a < n_pts and 0 <= b < n_pts and 0 <= c < n_pts):
                    continue
                
                valid_angles.append(ang)
                pA = np.array(pts[a], dtype=float)
                pB = np.array(pts[b], dtype=float)
                pC = np.array(pts[c], dtype=float)
                
                # Dibuja líneas del ángulo
                try:
                    actor1 = self.plotter.add_mesh(
                        pv.Line(pB, pA),
                        color="orange",
                        line_width=4,
                        render=False
                    )
                    self._angle_actors.append(actor1)
                except Exception as e:
                    self._debug(f"Error dibujando línea B-A: {e}")
                
                try:
                    actor2 = self.plotter.add_mesh(
                        pv.Line(pB, pC),
                        color="orange",
                        line_width=4,
                        render=False
                    )
                    self._angle_actors.append(actor2)
                except Exception as e:
                    self._debug(f"Error dibujando línea B-C: {e}")
                
                # Label del ángulo
                try:
                    label_actor = _capture_new_props(lambda: self.plotter.add_point_labels(
                        [pB],
                        [f"ang={float(ang['angle']):.1f}°"],
                        font_size=14,
                        text_color="white",
                        point_size=0,
                        shape_opacity=0.25,
                        render=False
                    ))
                    self._angle_actors.append(label_actor)
                except Exception as e:
                    self._debug(f"Error dibujando label: {e}")
            
            # Actualiza lista de ángulos válidos
            self._angles_by_layer[layer_index] = valid_angles
    
    def validate_inspection_state(self):
        """
        Valida que el estado interno sea consistente.
        Útil para debugging.
        """
        issues = []
        
        for layer_index, angles in self._angles_by_layer.items():
            pts = self.get_inspection_points_for_layer(layer_index)
            n_pts = len(pts)
            
            invalid_count = 0
            for ang in angles:
                a, b, c = ang["a"], ang["b"], ang["c"]
                if not (0 <= a < n_pts and 0 <= b < n_pts and 0 <= c < n_pts):
                    invalid_count += 1
            
            if invalid_count > 0:
                issues.append(
                    f"Capa {layer_index}: {invalid_count} ángulos con índices inválidos "
                    f"(puntos: {n_pts})"
                )
        
        return issues

    def create_angle(self, layer_index, a_idx, b_idx, c_idx):
        pts = self.get_inspection_points_for_layer(layer_index)
        n = len(pts)
        if any(i < 0 or i >= n for i in (a_idx, b_idx, c_idx)):
            return False, "Índices de puntos inválidos."
        if b_idx in (a_idx, c_idx) or a_idx == c_idx:
            return False, "Los tres puntos deben ser distintos."

        adj = self._layer_adjacency(layer_index)
        if not self._has_path(adj, a_idx, b_idx) or not self._has_path(adj, b_idx, c_idx):
            return False, "No hay unión entre A-B o B-C (según segmentos activados)."

        a = np.array(pts[a_idx], dtype=float)
        b = np.array(pts[b_idx], dtype=float)
        c = np.array(pts[c_idx], dtype=float)
        v1 = a - b
        v2 = c - b
        n1 = float(np.linalg.norm(v1))
        n2 = float(np.linalg.norm(v2))
        if n1 <= 1e-12 or n2 <= 1e-12:
            return False, "No se puede calcular el ángulo (segmento degenerado)."
        cosang = float(np.dot(v1, v2) / (n1 * n2))
        cosang = max(-1.0, min(1.0, cosang))
        angle = float(np.degrees(np.arccos(cosang)))

        self._angles_by_layer.setdefault(layer_index, []).append({
            "a": int(a_idx), "b": int(b_idx), "c": int(c_idx), "angle": angle
        })
        self._rebuild_angles_overlay()
        self.plotter.render()
        return True, f"Ángulo creado: {angle:.1f}°"

    def zoom_to_point(self, pt):
        try:
            pt = np.array(pt, dtype=float).reshape(3,)
        except Exception:
            return False

        r = float(self._inspection_eps() * 0.5)
        if r <= 0:
            r = 0.1
        bounds = (pt[0] - r, pt[0] + r, pt[1] - r, pt[1] + r, pt[2] - r, pt[2] + r)
        try:
            self.plotter.renderer.ResetCamera(bounds)
        except TypeError:
            self.plotter.renderer.ResetCamera(*bounds)
        self.plotter.render()
        return True
    

    def clear_inspection(self):
        """Limpia COMPLETAMENTE todos los puntos, segmentos, ángulos y visualización"""

        def _remove_any(a):
            if a is None:
                return
            # PyVista puede devolver listas/tuplas de actores (labels, etc.)
            if isinstance(a, dict):
                for sub in list(a.values()):
                    _remove_any(sub)
                return
            if isinstance(a, (list, tuple, set)):
                for sub in list(a):
                    _remove_any(sub)
                return
            # Algunas etiquetas (add_point_labels) se renderizan como actores 2D;
            # remove_actor no siempre los elimina completamente del renderer.
            try:
                ren = getattr(self.plotter, "renderer", None)
                if ren is not None:
                    try:
                        ren.RemoveActor2D(a)
                    except Exception:
                        pass
                    try:
                        ren.RemoveActor(a)
                    except Exception:
                        pass
            except Exception:
                pass
            try:
                self.plotter.remove_actor(a, render=False)
                return
            except Exception:
                pass
            try:
                a.SetVisibility(False)
            except Exception:
                pass

        # Limpia visualización de puntos/líneas
        for actor in list(self._inspect_actors):
            _remove_any(actor)
        self._inspect_actors.clear()

        def _remove_prop(p):
            if p is None:
                return
            try:
                ren = getattr(self.plotter, "renderer", None)
                if ren is not None:
                    try:
                        ren.RemoveViewProp(p)
                    except Exception:
                        pass
                    try:
                        ren.RemoveActor2D(p)
                    except Exception:
                        pass
                    try:
                        ren.RemoveActor(p)
                    except Exception:
                        pass
            except Exception:
                pass

        # Limpia props 2D capturados de las labels (estos suelen dejar "motas")
        for p in list(self._inspect_label_props):
            _remove_prop(p)
        self._inspect_label_props.clear()

        # Limpia visualización de ángulos
        for actor in list(self._angle_actors):
            _remove_any(actor)
        self._angle_actors.clear()
        self._angle_label_props.clear()

        def _snapshot_props():
            ren = getattr(self.plotter, "renderer", None)
            if ren is None:
                return []
            props = []
            try:
                col = ren.GetViewProps()
                col.InitTraversal()
                for _ in range(col.GetNumberOfItems()):
                    props.append(col.GetNextProp())
            except Exception:
                pass
            return props

        def _capture_new_props(fn):
            before = set(map(id, _snapshot_props()))
            result = fn()
            for p in _snapshot_props():
                if id(p) not in before:
                    self._angle_label_props.add(p)
            return result

        for p in list(self._angle_label_props):
            _remove_prop(p)
        self._angle_label_props.clear()

        # Limpia estado
        self._inspect_last_point = None
        self._inspect_count = 0
        self._inspect_points = []
        self._inspect_segments = {}
        self._inspect_extra_edges = {}
        self._angle_pending = []
        self._angles_by_layer = {}  # ✅ FIX: limpia también los ángulos

        # Fuerza overlay vacío para evitar actores residuales no trackeados
        try:
            self._rebuild_inspection_overlay()
            self._rebuild_angles_overlay()
        except Exception:
            pass

        # Reset de picking para eliminar cualquier actor interno residual del picker
        try:
            self._restore_picking_mode()
        except Exception:
            pass

        # Fuerza un refresh completo de la escena para limpiar restos 2D de VTK
        try:
            self.plotter.update()
        except Exception:
            pass

        self.plotter.render()

    def _restore_picking_mode(self):
        """
        Restaura el modo de picking activo sin tocar flags. Esto también limpia
        actores internos creados por PyVista durante el picking.
        """
        self.plotter.disable_picking()
        if self.inspection_enabled:
            self.plotter.enable_point_picking(
                callback=self._callback_inspect_point,
                tolerance=0.008,
                left_clicking=True,
                show_message=False,
                show_point=False,
                clear_on_no_selection=False,
                use_picker=True,
            )
        elif self.angle_mode_enabled:
            self.plotter.enable_point_picking(
                callback=self._callback_angle_pick,
                tolerance=0.008,
                left_clicking=True,
                show_message=False,
                show_point=False,
                clear_on_no_selection=False,
                use_picker=True,
            )
        else:
            self.plotter.enable_mesh_picking(
                callback=self._callback_actor,
                left_clicking=False,
                show=False,
                show_message=False,
                use_actor=True,
            )
    
    
    def clear_inspection_layer(self, layer_index):
        """Limpia puntos, segmentos, aristas extra y ángulos de una capa específica"""
        # Elimina puntos de esta capa
        self._inspect_points = [p for p in self._inspect_points if p.get("layer") != layer_index]
        
        # Elimina datos asociados
        self._inspect_segments.pop(layer_index, None)
        self._inspect_extra_edges.pop(layer_index, None)
        self._angles_by_layer.pop(layer_index, None)  # ✅ FIX: era self._angles
        
        # Reconstruye visualización completa
        self._rebuild_inspection_overlay()
        self._rebuild_angles_overlay()
        self.plotter.render()

    def set_inspection_colors(self, point_color=None, line_color=None):
        if point_color is not None:
            self.inspect_point_color = point_color
        if line_color is not None:
            self.inspect_line_color = line_color
        self._rebuild_inspection_overlay()
        self.plotter.render()

    def get_inspection_points_for_layer(self, layer_index):
        return [p["pt"] for p in self._inspect_points if p.get("layer") == layer_index]
    
    def get_inspection_points_info_for_layer(self, layer_index):
        return [
            {"pt": p["pt"], "name": p.get("name")}
            for p in self._inspect_points
            if p.get("layer") == layer_index
        ]

    def get_inspection_segments_for_layer(self, layer_index):
        points = self.get_inspection_points_for_layer(layer_index)
        segs = self._inspect_segments.get(layer_index)
        if segs is None:
            segs = [True] * max(0, len(points) - 1)
            self._inspect_segments[layer_index] = segs
        # Normalize length
        need = max(0, len(points) - 1)
        if len(segs) < need:
            segs.extend([True] * (need - len(segs)))
        elif len(segs) > need:
            del segs[need:]
        return segs
    
    def get_inspection_extra_edges_for_layer(self, layer_index):
        edges = self._inspect_extra_edges.get(layer_index)
        if edges is None:
            edges = []
            self._inspect_extra_edges[layer_index] = edges
        for e in edges:
            a = int(e["a"])
            b = int(e["b"])
            if b < a:
                e["a"], e["b"] = b, a
            if "enabled" not in e:
                e["enabled"] = True
        edges.sort(key=lambda x: (int(x["a"]), int(x["b"])))
        return edges

    def add_inspection_extra_edge(self, layer_index, a_idx, b_idx):
        a_idx = int(a_idx)
        b_idx = int(b_idx)
        if a_idx == b_idx:
            return False
        pts = self.get_inspection_points_for_layer(layer_index)
        n = len(pts)
        if a_idx < 0 or b_idx < 0 or a_idx >= n or b_idx >= n:
            return False
        a, b = (a_idx, b_idx) if a_idx < b_idx else (b_idx, a_idx)
        edges = self.get_inspection_extra_edges_for_layer(layer_index)
        for e in edges:
            if int(e["a"]) == a and int(e["b"]) == b:
                e["enabled"] = True
                self._rebuild_inspection_overlay()
                self.plotter.render()
                return True
        edges.append({"a": a, "b": b, "enabled": True})
        self._rebuild_inspection_overlay()
        self.plotter.render()
        return True

    def delete_inspection_extra_edge(self, layer_index, edge_index):
        edges = self.get_inspection_extra_edges_for_layer(layer_index)
        if edge_index < 0 or edge_index >= len(edges):
            return False
        edges.pop(edge_index)
        self._rebuild_inspection_overlay()
        self.plotter.render()
        return True

    def set_inspection_extra_edge_enabled(self, layer_index, edge_index, enabled):
        edges = self.get_inspection_extra_edges_for_layer(layer_index)
        if edge_index < 0 or edge_index >= len(edges):
            return False
        edges[edge_index]["enabled"] = bool(enabled)
        self._rebuild_inspection_overlay()
        self.plotter.render()
        return True

    def set_inspection_segment_enabled(self, layer_index, segment_index, enabled):
        segs = self.get_inspection_segments_for_layer(layer_index)
        if segment_index < 0 or segment_index >= len(segs):
            return False
        segs[segment_index] = bool(enabled)
        self._rebuild_inspection_overlay()
        self.plotter.render()
        return True
    
    def _layer_point_entries(self, layer_index):
        entries = []
        for global_idx, entry in enumerate(self._inspect_points):
            if entry.get("layer") == layer_index:
                entries.append((global_idx, entry))
        return entries

    def delete_inspection_point(self, layer_index, point_index):
        """Elimina un punto y limpia todo lo asociado (ángulos, segmentos, etc)"""
        entries = self._layer_point_entries(layer_index)
        if point_index < 0 or point_index >= len(entries):
            return False
        
        global_idx, _entry = entries[point_index]
        removed_point = self._inspect_points.pop(global_idx)
        
        # Normaliza segmentos después de remover punto
        if layer_index in self._inspect_segments:
            self.get_inspection_segments_for_layer(layer_index)
        
        
        angles = self._angles_by_layer.get(layer_index, [])
        remaining_angles = []
        
        pts_in_layer = self.get_inspection_points_for_layer(layer_index)
        n_pts = len(pts_in_layer)
        
        for ang in angles:
            a, b, c = ang["a"], ang["b"], ang["c"]
            # Si alguno de los índices es inválido, elimina el ángulo
            if not (0 <= a < n_pts and 0 <= b < n_pts and 0 <= c < n_pts):
                continue  # Salta este ángulo (lo elimina)
            remaining_angles.append(ang)
        
        self._angles_by_layer[layer_index] = remaining_angles
        
        # Reconstruye visualización
        self._rebuild_inspection_overlay()
        self._rebuild_angles_overlay()
        self.plotter.render()
        return True
 

    def rename_inspection_point(self, layer_index, point_index, name):
        entries = self._layer_point_entries(layer_index)
        if point_index < 0 or point_index >= len(entries):
            return False
        global_idx, _entry = entries[point_index]
        name = (name or "").strip()
        self._inspect_points[global_idx]["name"] = name if name else None
        self._rebuild_inspection_overlay()
        self.plotter.render()
        return True

    def get_layer_polydata_items(self, index):
        if index < 0 or index >= len(self.capas):
            return []
        capa = self.capas[index]
        items = []

        def actor_to_poly(actor):
            if actor is None:
                return None
            try:
                vtk_poly = actor.GetMapper().GetInput()
                return pv.wrap(vtk_poly)
            except Exception:
                return None

        if capa.tipo == "LINESTRING":
            for key, actor in capa.actores.items():
                poly = actor_to_poly(actor)
                if poly is not None:
                    items.append((key, poly))
        else:
            poly = actor_to_poly(capa.actores)
            if poly is not None:
                items.append((capa.tipo, poly))
        return items

    def _inspection_eps(self):
        try:
            b = self.plotter.bounds
            if b is None:
                return 1e-6
            dx = float(b[1] - b[0])
            dy = float(b[3] - b[2])
            dz = float(b[5] - b[4])
            diag = float(np.sqrt(dx * dx + dy * dy + dz * dz))
            if diag <= 0:
                return 1e-6
            return max(1e-6, 0.0025 * diag)
        except Exception:
            return 1e-6

    def _reconnect_angles_after_point_removal(self, layer_index):
        """
        Cuando se elimina un punto, reasigna índices de ángulos si hay cambios
        Útil si la eliminación afecta múltiples ángulos
        """
        pts = self.get_inspection_points_for_layer(layer_index)
        n_pts = len(pts)
        angles = self._angles_by_layer.get(layer_index, [])
        
        # Filtra ángulos con índices inválidos
        valid_angles = []
        for ang in angles:
            a, b, c = ang["a"], ang["b"], ang["c"]
            if 0 <= a < n_pts and 0 <= b < n_pts and 0 <= c < n_pts:
                valid_angles.append(ang)
        
        self._angles_by_layer[layer_index] = valid_angles
        return len(angles) - len(valid_angles)  # Retorna cuántos se eliminaron
 

    def _rebuild_inspection_overlay(self):
        # Clear current overlay actors
        for actor in list(self._inspect_actors):
            try:
                self.plotter.remove_actor(actor, render=False)
            except Exception:
                try:
                    actor.SetVisibility(False)
                except Exception:
                    pass
        self._inspect_actors.clear()
        self._inspect_label_props.clear()

        def _snapshot_props():
            ren = getattr(self.plotter, "renderer", None)
            if ren is None:
                return []
            props = []
            try:
                col = ren.GetViewProps()
                col.InitTraversal()
                for _ in range(col.GetNumberOfItems()):
                    props.append(col.GetNextProp())
            except Exception:
                pass
            return props

        def _capture_new_props(fn):
            before = set(map(id, _snapshot_props()))
            result = fn()
            for p in _snapshot_props():
                if id(p) not in before:
                    self._inspect_label_props.add(p)
            return result

        # Group points by layer
        by_layer = {}
        for entry in self._inspect_points:
            layer = entry.get("layer")
            by_layer.setdefault(layer, []).append(entry)

        for layer, entries in by_layer.items():
            pts = [e["pt"] for e in entries]

            if layer is None:
                layer_label_prefix = "P"
            else:
                layer_label_prefix = f"L{layer + 1}-P"

            segs = (
                self.get_inspection_segments_for_layer(layer)
                if layer is not None
                else [True] * max(0, len(pts) - 1)
            )

            last_pt = None

            # 🔹 LOOP PRINCIPAL: puntos + líneas consecutivas
            for idx, pt in enumerate(pts, start=1):
                name = entries[idx - 1].get("name")
                label = name if name else f"{layer_label_prefix}{idx}"

                # Punto
                try:
                    marker_actor = self.plotter.add_mesh(
                        pv.PolyData(np.array(pt, dtype=float).reshape(1, 3)),
                        color=self.inspect_point_color,
                        point_size=8,
                        render_points_as_spheres=True
                    )
                    self._inspect_actors.append(marker_actor)
                except Exception:
                    pass

                # Label
                try:
                    label_actor = _capture_new_props(lambda: self.plotter.add_point_labels(
                        [pt],
                        [label],
                        font_size=16,
                        text_color="white",
                        point_size=0,
                        shape_opacity=0.35
                    ))
                    self._inspect_actors.append(label_actor)
                except Exception:
                    pass

                # 🔥 LÍNEA ENTRE PUNTOS CONSECUTIVOS (CORREGIDO)
                if last_pt is not None:
                    seg_index = idx - 2
                    enabled = True

                    if layer is not None and seg_index < len(segs):
                        enabled = bool(segs[seg_index])

                    if enabled:
                        try:
                            line_actor = self.plotter.add_mesh(
                                pv.Line(last_pt, pt),
                                color=self.inspect_line_color,
                                line_width=3
                            )
                            self._inspect_actors.append(line_actor)
                        except Exception:
                            pass

                        try:
                            vec = np.array(pt) - np.array(last_pt)
                            dx, dy, dz = vec
                            d_xy = float(np.sqrt(dx * dx + dy * dy))
                            d_3d = float(np.sqrt(dx * dx + dy * dy + dz * dz))

                            mid = (np.array(last_pt) + np.array(pt)) / 2.0
                            dist_label_actor = _capture_new_props(lambda: self.plotter.add_point_labels(
                                [mid],
                                [f"d={d_3d:.3f} | xy={d_xy:.3f} | dz={dz:.3f}"],
                                font_size=18,
                                text_color="white",
                                point_size=0,
                                shape_opacity=0.35
                            ))
                            self._inspect_actors.append(dist_label_actor)
                        except Exception:
                            pass

                last_pt = pt

            # 🔹 EXTRA EDGES (fuera del loop)
            if layer is not None:
                edges = self.get_inspection_extra_edges_for_layer(layer)
                for e in edges:
                    if not e.get("enabled", True):
                        continue

                    a = int(e["a"])
                    b = int(e["b"])

                    if a < 0 or b < 0 or a >= len(pts) or b >= len(pts):
                        continue

                    p1 = np.array(pts[a], dtype=float)
                    p2 = np.array(pts[b], dtype=float)

                    try:
                        line_actor = self.plotter.add_mesh(
                            pv.Line(p1, p2),
                            color=self.inspect_line_color,
                            line_width=3
                        )
                        self._inspect_actors.append(line_actor)
                    except Exception:
                        pass

            # 🔹 ÁNGULOS (igual que antes)
            if len(pts) >= 3 and layer is not None:
                for i in range(1, len(pts) - 1):
                    if i - 1 < 0 or i >= len(segs):
                        continue
                    if not (segs[i - 1] and segs[i]):
                        continue

                    a = np.array(pts[i - 1], dtype=float)
                    b = np.array(pts[i], dtype=float)
                    c = np.array(pts[i + 1], dtype=float)

                    v1 = a - b
                    v2 = c - b

                    n1 = float(np.linalg.norm(v1))
                    n2 = float(np.linalg.norm(v2))

                    if n1 <= 1e-12 or n2 <= 1e-12:
                        continue

                    cosang = float(np.dot(v1, v2) / (n1 * n2))
                    cosang = max(-1.0, min(1.0, cosang))
                    ang = float(np.degrees(np.arccos(cosang)))

                    try:
                        ang_actor = _capture_new_props(lambda: self.plotter.add_point_labels(
                            [b],
                            [f"ang={ang:.1f}°"],
                            font_size=16,
                            text_color="white",
                            point_size=0,
                            shape_opacity=0.35
                        ))
                        self._inspect_actors.append(ang_actor)
                    except Exception:
                        pass

    def _callback_inspect_point(self, picked_point, picker=None):
        if picked_point is None:
            return

        pt = np.array(picked_point, dtype=float)
        actor = None
        if picker is not None:
            try:
                actor = picker.GetActor()
            except Exception:
                actor = None
        if actor is None:
            actor = getattr(self.plotter, "picked_actor", None)
        layer_index = self._find_layer_by_actor(actor) if actor is not None else None

        # If clicking near an existing inspection point (any layer), delete it.
        eps = self._inspection_eps()
        if self._inspect_points:
            dists = [float(np.linalg.norm(np.array(p["pt"], dtype=float) - pt)) for p in self._inspect_points]
            min_idx = int(np.argmin(dists))
            if dists[min_idx] <= eps:
                removed = self._inspect_points.pop(min_idx)
                removed_layer = removed.get("layer")
                if removed_layer in self._inspect_segments:
                    # normalize segments length after removal
                    self.get_inspection_segments_for_layer(removed_layer)
                self._rebuild_inspection_overlay()
                self.plotter.render()
                self._log("INSPECCIÓN\nPunto eliminado")
                return

        # Otherwise add point and rebuild overlay
        self._inspect_points.append({"pt": pt, "layer": layer_index, "name": None})
        if layer_index is not None:
            self.get_inspection_segments_for_layer(layer_index)
            self.get_inspection_extra_edges_for_layer(layer_index)
        self._rebuild_inspection_overlay()

        self.plotter.render()

        capa_txt = f"{layer_index + 1}" if layer_index is not None else "N/D"
        actor_tipo = None
        if actor is not None and actor in self.actor_info:
            actor_tipo = self.actor_info[actor].get("Tipo")
        if actor_tipo is None and layer_index is not None:
            actor_tipo = self.capas[layer_index].tipo
        actor_tipo = actor_tipo or "N/D"

        msg = (
            "INSPECCIÓN\n"
            f"Capa: {capa_txt}\n"
            f"Tipo: {actor_tipo}\n"
            f"Punto: ({pt[0]:.6f}, {pt[1]:.6f}, {pt[2]:.6f})"
        )
        self._log(msg)

    # ---------------------------------------------------
    # UTILIDADES INTERNAS
    # ---------------------------------------------------
    def _debug(self, *args):
        if self.debug_3d:
            print(*args)

    def _perf(self, *args):
        if self.performance_debug or self.debug_3d:
            print(*args)

    def _merge_in_batches(self, meshes, clean=False):
        if not meshes:
            return None

        if len(meshes) == 1:
            mesh = meshes[0]
            if clean and mesh is not None:
                mesh.clean(inplace=True)
            return mesh

        batch_size = max(1, self.batch_size)
        merged_batches = []

        for i in range(0, len(meshes), batch_size):
            batch = meshes[i:i + batch_size]
            try:
                merged = pv.merge(batch)
                if clean:
                    merged.clean(inplace=True)
                merged_batches.append(merged)
            except Exception:
                self._debug(f"❌ ERROR uniendo lote {i // batch_size + 1}")
                traceback.print_exc()

        if not merged_batches:
            return None

        if len(merged_batches) == 1:
            return merged_batches[0]

        final_mesh = pv.merge(merged_batches)
        if clean:
            final_mesh.clean(inplace=True)
        return final_mesh

    def _build_polygon_mesh(self, polygons, clean=True):
        if not polygons:
            return None

        all_points = []
        all_faces = []
        point_offset = 0

        for pts in polygons:
            if len(pts) < 3:
                continue

            all_points.append(pts)
            all_faces.extend([len(pts), *range(point_offset, point_offset + len(pts))])
            point_offset += len(pts)

        if not all_points:
            return None

        mesh = pv.PolyData(np.vstack(all_points), np.array(all_faces))
        if clean:
            mesh.clean(inplace=True)
        return mesh

    def _parsear_cono(self, valor):
        if self.debug_3d:
            return parsear_conos_keller_debug(valor)

        with io.StringIO() as stdout_buf, io.StringIO() as stderr_buf:
            with redirect_stdout(stdout_buf), redirect_stderr(stderr_buf):
                return parsear_conos_keller_debug(valor)

    def _new_summary(self):
        return {
            "success": False,
            "error": None,
            "rows": 0,
            "stats": {},
            "added_layers": 0,
        }

    def ejecutar_sql(self, sql_query: str, conn):
        if not sql_query.strip():
            raise ValueError("La consulta SQL está vacía")

        summary = self._new_summary()

        try:
            sql_start = time.perf_counter()
            cur = conn.cursor()
            cur.execute(sql_query)
            resultados = cur.fetchall()
            cur.close()
            sql_elapsed = time.perf_counter() - sql_start
            summary["rows"] = len(resultados)
            return resultados, sql_elapsed, summary
        except Exception as exc:
            try:
                conn.rollback()
            except Exception:
                pass
            summary["error"] = str(exc)
            return None, 0.0, summary

    def preparar_datos_consulta(self, resultados, height=10, resolution=60):
        stats = {
            "filas": len(resultados),
            "conos": 0,
            "geometrias": 0,
            "polygons": 0,
            "linestrings": 0,
            "points": 0,
        }
        tiempos = {
            "parseo_conos": 0.0,
            "parseo_geometrias": 0.0,
        }
        prepared = {
            "polys": [],
            "puntos": [],
            "rayos": {"directo": [], "reflejado": [], "difractado": []},
            "conos": [],
        }

        def looks_like_geom(value):
            if value is None:
                return False

            if isinstance(value, (bytes, bytearray, memoryview)):
                b = bytes(value)
                return len(b) >= 5 and b[0] in (0, 1)

            if not isinstance(value, str):
                return False

            s = value.strip()
            if not s:
                return False

            if s.startswith("(010F"):
                return True

            up = s.upper()
            if up.startswith("SRID="):
                return True

            for prefix in (
                "POINT",
                "LINESTRING",
                "POLYGON",
                "MULTIPOINT",
                "MULTILINESTRING",
                "MULTIPOLYGON",
                "TIN",
                "POLYHEDRALSURFACE",
                "GEOMETRYCOLLECTION",
            ):
                if up.startswith(prefix):
                    return True

            if "(" not in s and len(s) % 2 == 0 and s[:2] in ("00", "01"):
                is_hex = True
                for ch in s:
                    if ch not in "0123456789abcdefABCDEF":
                        is_hex = False
                        break
                return is_hex

            return False

        for i, fila in enumerate(resultados):
            try:
                if not fila:
                    continue

                for valor in fila:
                    if not looks_like_geom(valor):
                        continue

                    if isinstance(valor, str) and valor.strip().startswith("(010F"):
                        parse_cono_start = time.perf_counter()
                        vertex, axis, theta = self._parsear_cono(valor)
                        tiempos["parseo_conos"] += time.perf_counter() - parse_cono_start

                        height_cono = height
                        radius = height_cono * np.tan(abs(theta))
                        center = vertex + axis * (height_cono / 2)

                        prepared["conos"].append({
                            "center": center,
                            "direction": -axis,
                            "height": height_cono,
                            "radius": radius,
                            "resolution": resolution,
                        })
                        stats["conos"] += 1
                        continue

                    parse_geom_start = time.perf_counter()
                    geoms = parse_ewkt(valor)
                    tiempos["parseo_geometrias"] += time.perf_counter() - parse_geom_start

                    for tipo, pts in geoms:
                        if not pts:
                            continue

                        pts = np.array(pts)
                        stats["geometrias"] += 1

                        if tipo == "POLYGON" and len(pts) >= 3:
                            prepared["polys"].append(pts)
                            stats["polygons"] += 1
                        elif tipo == "LINESTRING" and len(pts) >= 2:
                            clase = clasificar_rayo(pts)
                            prepared["rayos"][clase].append(pts)
                            stats["linestrings"] += 1
                        elif tipo == "POINT":
                            prepared["puntos"].append(pts)
                            stats["points"] += 1
            except Exception as exc:
                print(f"❌ ERROR procesando fila {i}: {type(exc).__name__}: {exc}")
                if self.debug_3d:
                    try:
                        print(f"Valor tipo={type(valor).__name__} repr={repr(valor)[:200]}")
                    except Exception:
                        pass
                    traceback.print_exc()

        return prepared, stats, tiempos

    def aplicar_datos_preparados(self, prepared, sql_query, stats, sql_elapsed=0.0):
        total_start = time.perf_counter()
        capas_antes = len(self.capas)
        tiempos = {
            "sql": sql_elapsed,
            "parseo_conos": 0.0,
            "parseo_geometrias": 0.0,
            "construccion_conos": 0.0,
            "construccion_poligonos": 0.0,
            "construccion_puntos": 0.0,
            "construccion_rayos": 0.0,
            "merge_conos": 0.0,
            "merge_poligonos": 0.0,
            "merge_puntos": 0.0,
        }

        self.plotter.enable_render = False
        try:
            meshes_conos = []
            for cono in prepared["conos"]:
                build_cone_start = time.perf_counter()
                mesh_cono = pv.Cone(
                    center=cono["center"],
                    direction=cono["direction"],
                    height=cono["height"],
                    radius=cono["radius"],
                    resolution=cono["resolution"]
                )
                tiempos["construccion_conos"] += time.perf_counter() - build_cone_start
                meshes_conos.append(mesh_cono)

            if meshes_conos:
                try:
                    merge_conos_start = time.perf_counter()
                    mesh_final = self._merge_in_batches(meshes_conos, clean=False)
                    tiempos["merge_conos"] += time.perf_counter() - merge_conos_start
                    if mesh_final is not None:
                        actor = self.plotter.add_mesh(mesh_final, color="cyan", opacity=0.5)
                        metadata = {
                            "Tipo": "CONE",
                            "Cantidad": len(meshes_conos),
                            "Altura": prepared["conos"][0]["height"]
                        }
                        self.actor_info[actor] = metadata
                        self.capas.append(Capa("CONE", actor, sql_query, metadata=metadata))
                        self._register_layer_actors(len(self.capas) - 1)
                except Exception:
                    print("❌ ERROR uniendo todos los conos")
                    if self.debug_3d:
                        traceback.print_exc()

            actores_rayos = {}
            colores = {"directo": "green", "reflejado": "yellow", "difractado": "red"}
            for tipo, lista in prepared["rayos"].items():
                try:
                    rayos_start = time.perf_counter()
                    mesh = crear_mesh_lineas(lista)
                    tiempos["construccion_rayos"] += time.perf_counter() - rayos_start
                    if mesh:
                        actor = self.plotter.add_mesh(mesh, color=colores[tipo], line_width=2)
                        self.actor_info[actor] = {
                            "Tipo": f"RAYO {tipo.upper()}",
                            "Cantidad": len(lista)
                        }
                        actores_rayos[tipo] = actor
                    else:
                        actores_rayos[tipo] = None
                except Exception:
                    print("❌ ERROR creando mesh de rayos")
                    if self.debug_3d:
                        traceback.print_exc()

            if any(actores_rayos.values()):
                metadata = {
                    "Tipo": "LINESTRING",
                    "Directos": len(prepared["rayos"]["directo"]),
                    "Reflejados": len(prepared["rayos"]["reflejado"]),
                    "Difractados": len(prepared["rayos"]["difractado"]),
                    "Total": sum(len(lista) for lista in prepared["rayos"].values()),
                }
                self.capas.append(Capa("LINESTRING", actores_rayos, sql_query, metadata=metadata))
                self._register_layer_actors(len(self.capas) - 1)

            if prepared["polys"]:
                try:
                    build_polys_start = time.perf_counter()
                    mesh = self._build_polygon_mesh(prepared["polys"], clean=True)
                    tiempos["construccion_poligonos"] += time.perf_counter() - build_polys_start
                    if mesh is not None:
                        actor = self.plotter.add_mesh(mesh, color="red", opacity=0.9)
                        metadata = {
                            "Tipo": "POLYGON",
                            "Elementos": stats["polygons"],
                            "n de vértices": mesh.n_points
                        }
                        self.actor_info[actor] = metadata
                        self.capas.append(Capa("POLYGON", actor, sql_query, metadata=metadata))
                        self._register_layer_actors(len(self.capas) - 1)
                except Exception:
                    print("❌ ERROR creando polígonos")
                    if self.debug_3d:
                        traceback.print_exc()

            if prepared["puntos"]:
                try:
                    build_points_start = time.perf_counter()
                    puntos_poly = [pv.PolyData(pts) for pts in prepared["puntos"]]
                    tiempos["construccion_puntos"] += time.perf_counter() - build_points_start
                    merge_points_start = time.perf_counter()
                    mesh = self._merge_in_batches(puntos_poly, clean=True)
                    tiempos["merge_puntos"] += time.perf_counter() - merge_points_start
                    if mesh is not None:
                        actor = self.plotter.add_mesh(mesh, color="green", point_size=10)
                        metadata = {
                            "Tipo": "POINT",
                            "Elementos": stats["points"],
                            "n de vértices": mesh.n_points
                        }
                        self.actor_info[actor] = metadata
                        self.capas.append(Capa("POINT", actor, sql_query, metadata=metadata))
                        self._register_layer_actors(len(self.capas) - 1)
                except Exception:
                    print("❌ ERROR creando puntos")
                    if self.debug_3d:
                        traceback.print_exc()
        finally:
            self.plotter.enable_render = True
            self.plotter.render()

        summary = self._new_summary()
        summary["success"] = True
        summary["rows"] = stats["filas"]
        summary["stats"] = dict(stats)
        summary["added_layers"] = len(self.capas) - capas_antes
        summary["total_time"] = time.perf_counter() - total_start

        if self.performance_debug or self.debug_3d:
            self._perf("\n========== RESUMEN RENDIMIENTO ==========")
            self._perf(
                "Filas:", stats["filas"],
                "| Geometrías:", stats["geometrias"],
                "| Conos:", stats["conos"],
                "| Polígonos:", stats["polygons"],
                "| Líneas:", stats["linestrings"],
                "| Puntos:", stats["points"]
            )
            self._perf(
                f"SQL: {tiempos['sql']:.4f}s | "
                f"Parseo geoms: 0.0000s | "
                f"Parseo conos: 0.0000s"
            )
            self._perf(
                f"Build polys: {tiempos['construccion_poligonos']:.4f}s | "
                f"Build rays: {tiempos['construccion_rayos']:.4f}s | "
                f"Build points: {tiempos['construccion_puntos']:.4f}s | "
                f"Build cones: {tiempos['construccion_conos']:.4f}s"
            )
            self._perf(
                f"Merge polys: {tiempos['merge_poligonos']:.4f}s | "
                f"Merge points: {tiempos['merge_puntos']:.4f}s | "
                f"Merge cones: {tiempos['merge_conos']:.4f}s"
            )
            self._perf(f"Total: {summary['total_time']:.4f}s")

        return summary

    # ---------------------------------------------------
    # CONSULTA PRINCIPAL
    # ---------------------------------------------------
    def ejecutar_consulta(self, sql_query: str, conn, sql_conos: str = None, height=10, resolution=60):
        """
        Ejecuta consultas SQL:
        - sql_query: geometrías normales y conos
        - sql_conos: reservado para compatibilidad
        """
        resultados, sql_elapsed, summary = self.ejecutar_sql(sql_query, conn)
        if resultados is None:
            print("❌ ERROR ejecutando query")
            if summary["error"]:
                print(summary["error"])
            return summary

        prepared, stats, parse_times = self.preparar_datos_consulta(resultados, height=height, resolution=resolution)
        summary = self.aplicar_datos_preparados(prepared, sql_query, stats, sql_elapsed=sql_elapsed)
        if self.performance_debug or self.debug_3d:
            self._perf(
                f"Parseo geoms (worker/main): {parse_times['parseo_geometrias']:.4f}s | "
                f"Parseo conos (worker/main): {parse_times['parseo_conos']:.4f}s"
            )
        return summary

    # ---------------------------------------------------
    # GRID
    # ---------------------------------------------------
    def _show_grid_with_bounds(self, bounds=None):
        self.hide_grid(render=False)
        self.grid_actor = self.plotter.show_bounds(
            bounds=bounds,
            grid="front",
            location="outer",
            all_edges=True
        )
        self.grid_visible = True
        self.grid_bounds = bounds
        self.plotter.render()

    def show_grid_scene(self):
        self._show_grid_with_bounds(bounds=None)

    def show_grid_capa(self, index):
        bounds = self._get_bounds_capa(index)
        if bounds is None:
            return False

        self._show_grid_with_bounds(bounds=bounds)
        return True

    def hide_grid(self, render=True):
        try:
            self.plotter.remove_bounds_axes()
        except Exception:
            pass

        try:
            self.plotter.remove_bounding_box(render=False)
        except Exception:
            pass

        if self.grid_actor is not None:
            try:
                self.plotter.remove_actor(self.grid_actor, render=False)
            except Exception:
                try:
                    self.grid_actor.SetVisibility(False)
                except Exception:
                    pass

        self.grid_actor = None
        self.grid_visible = False
        self.grid_bounds = None

        if render:
            self.plotter.render()

    def reset_camera(self):
        self.plotter.reset_camera()
        self.plotter.render()

    def vista_superior(self):
        self.plotter.view_xy()
        self.plotter.reset_camera()
        self.plotter.render()

    def vista_frontal(self):
        self.plotter.view_xz()
        self.plotter.reset_camera()
        self.plotter.render()

    def vista_lateral(self):
        self.plotter.view_yz()
        self.plotter.reset_camera()
        self.plotter.render()

    def _get_bounds_capa(self, index):
        if index < 0 or index >= len(self.capas):
            return None

        capa = self.capas[index]
        actores = capa.actores.values() if capa.tipo == "LINESTRING" else [capa.actores]

        bounds_list = []
        for actor in actores:
            if not actor:
                continue
            bounds = actor.GetBounds()
            if not bounds:
                continue
            if bounds[0] > bounds[1] or bounds[2] > bounds[3] or bounds[4] > bounds[5]:
                continue
            bounds_list.append(bounds)

        if not bounds_list:
            return None

        return (
            min(bounds[0] for bounds in bounds_list),
            max(bounds[1] for bounds in bounds_list),
            min(bounds[2] for bounds in bounds_list),
            max(bounds[3] for bounds in bounds_list),
            min(bounds[4] for bounds in bounds_list),
            max(bounds[5] for bounds in bounds_list),
        )

    def zoom_capa(self, index):
        bounds = self._get_bounds_capa(index)
        if bounds is None:
            return False

        try:
            self.plotter.renderer.ResetCamera(bounds)
        except TypeError:
            self.plotter.renderer.ResetCamera(*bounds)

        self.plotter.render()
        return True

    # ---------------------------------------------------
    # CAPAS
    # ---------------------------------------------------
    def toggle_capa(self, index):
        if index < 0 or index >= len(self.capas):
            return
        self.capas[index].toggle_visible()
        self.plotter.render()

    def cambiar_opacidad(self, index, valor):
        if index < 0 or index >= len(self.capas):
            return
        self.capas[index].set_opacidad(valor / 100)
        self.plotter.render()

    def cambiar_color(self, index, color):
        if index < 0 or index >= len(self.capas):
            return
        self.capas[index].set_color(color)
        self.plotter.render()

    def borrar_capa(self, index):
        if index < 0 or index >= len(self.capas):
            return
        self.capas[index].remove(self.plotter)
        self.capas.pop(index)
        self.plotter.render()

    # ---------------------------------------------------
    # FILTRO DE RAYOS
    # ---------------------------------------------------
    def filtrar_rayos(self, directo, reflejado, difractado):
        for capa in self.capas:
            if capa.tipo != "LINESTRING":
                continue
            capa.actores["directo"] and capa.actores["directo"].SetVisibility(directo)
            capa.actores["reflejado"] and capa.actores["reflejado"].SetVisibility(reflejado)
            capa.actores["difractado"] and capa.actores["difractado"].SetVisibility(difractado)
        self.plotter.render()

    def set_info_callback(self, callback):
        self.info_callback = callback

    def _log(self, mensaje):
        if hasattr(self, "info_callback") and self.info_callback:
            self.info_callback(mensaje)
        else:
            print(mensaje)

    def _callback_actor(self, actor):
        self._debug("Click detectado")
        self._log("Click detectado")

        if actor is None:
            self._log("No se seleccionó ningún objeto")
            return

        if self.debug_3d:
            self._debug("Actores disponibles:")
            for a, info in self.actor_info.items():
                self._debug(a, info)

        info = self.actor_info.get(actor)

        if info:
            texto = "Información del actor seleccionado:\n"
            for k, v in info.items():
                texto += f"{k}: {v}\n"
            self._log(texto)
        else:
            self._log("Información no encontrada")
