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
from core.parser_cono import parsear_conos_keller_debug  # parser unificado para edge1 y keller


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

    # ---------------------------------------------------
    # CONSULTA PRINCIPAL
    # ---------------------------------------------------
    def ejecutar_consulta(self, sql_query: str, conn, sql_conos: str = None, height=10, resolution=60):
        """
        Ejecuta consultas SQL:
        - sql_query: geometrías normales y conos
        - sql_conos: reservado para compatibilidad
        """
        if not sql_query.strip():
            raise ValueError("La consulta SQL está vacía")

        summary = {
            "success": False,
            "error": None,
            "rows": 0,
            "stats": {},
            "added_layers": 0,
        }

        total_start = time.perf_counter()

        try:
            self._debug("\n========== DEBUG CONSULTA ==========")
            self._debug("SQL:", sql_query)

            sql_start = time.perf_counter()
            cur = conn.cursor()
            cur.execute(sql_query)
            resultados = cur.fetchall()
            cur.close()
            sql_elapsed = time.perf_counter() - sql_start
            summary["rows"] = len(resultados)

            self._debug("Filas obtenidas:", len(resultados))
            if self.debug_3d:
                self._debug("Primeras filas:", resultados[:3])

        except Exception as exc:
            try:
                conn.rollback()
            except Exception:
                pass
            summary["error"] = str(exc)
            print("❌ ERROR ejecutando query")
            traceback.print_exc()
            return summary

        self.plotter.enable_render = False
        capas_antes = len(self.capas)
        stats = None

        try:
            polys = []
            puntos = []
            rayos = {"directo": [], "reflejado": [], "difractado": []}
            meshes_conos = []
            stats = {
                "filas": len(resultados),
                "conos": 0,
                "geometrias": 0,
                "polygons": 0,
                "linestrings": 0,
                "points": 0,
            }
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

            for i, fila in enumerate(resultados):
                try:
                    if not fila:
                        continue

                    valor = fila[0]
                    self._debug(f"\n--- Fila {i} ---")
                    if self.debug_3d:
                        self._debug("Contenido:", fila)

                    if isinstance(valor, str) and valor.startswith("(010F"):
                        self._debug("✅ Detectado cono")

                        parse_cono_start = time.perf_counter()
                        vertex, axis, theta = self._parsear_cono(valor)
                        tiempos["parseo_conos"] += time.perf_counter() - parse_cono_start
                        self._debug(f"Fila {i} -> Vertex: {vertex}, Axis: {axis}, Theta: {theta}")

                        height_cono = height
                        radius = height_cono * np.tan(abs(theta))
                        center = vertex + axis * (height_cono / 2)

                        mesh_cono_start = time.perf_counter()
                        mesh_cono = pv.Cone(
                            center=center,
                            direction=-axis,
                            height=height_cono,
                            radius=radius,
                            resolution=resolution
                        )
                        tiempos["construccion_conos"] += time.perf_counter() - mesh_cono_start
                        meshes_conos.append(mesh_cono)
                        stats["conos"] += 1

                        self._debug(
                            f"Fila {i} -> Cono creado con centro {center}, "
                            f"dirección {axis}, altura {height_cono} y radio {radius}"
                        )
                    else:
                        self._debug("✅ Detectada geometría normal")
                        parse_geom_start = time.perf_counter()
                        geoms = parse_ewkt(valor)
                        tiempos["parseo_geometrias"] += time.perf_counter() - parse_geom_start

                        if self.debug_3d:
                            self._debug("Geometrías parseadas:", geoms)

                        for tipo, pts in geoms:
                            if not pts:
                                continue

                            pts = np.array(pts)
                            stats["geometrias"] += 1

                            if tipo == "POLYGON" and len(pts) >= 3:
                                polys.append(pts)
                                stats["polygons"] += 1

                            elif tipo == "LINESTRING" and len(pts) >= 2:
                                clase = clasificar_rayo(pts)
                                rayos[clase].append(pts)
                                stats["linestrings"] += 1

                            elif tipo == "POINT":
                                build_point_start = time.perf_counter()
                                puntos.append(pv.PolyData(pts))
                                tiempos["construccion_puntos"] += time.perf_counter() - build_point_start
                                stats["points"] += 1

                except Exception:
                    print(f"❌ ERROR procesando fila {i}")
                    if self.debug_3d:
                        traceback.print_exc()

            # -------------------------
            # Conos
            # -------------------------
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
                            "Altura": height
                        }
                        self.actor_info[actor] = metadata
                        self.capas.append(Capa("CONE", actor, sql_query, metadata=metadata))
                        self._debug("✅ Todos los conos de la consulta añadidos en una sola capa")
                except Exception:
                    print("❌ ERROR uniendo todos los conos")
                    if self.debug_3d:
                        traceback.print_exc()

            # -------------------------
            # Rayos
            # -------------------------
            actores_rayos = {}
            colores = {"directo": "green", "reflejado": "yellow", "difractado": "red"}

            for tipo, lista in rayos.items():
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
                    "Directos": len(rayos["directo"]),
                    "Reflejados": len(rayos["reflejado"]),
                    "Difractados": len(rayos["difractado"]),
                    "Total": sum(len(lista) for lista in rayos.values()),
                }
                self.capas.append(Capa("LINESTRING", actores_rayos, sql_query, metadata=metadata))

            # -------------------------
            # Polígonos
            # -------------------------
            if polys:
                try:
                    build_polys_start = time.perf_counter()
                    mesh = self._build_polygon_mesh(polys, clean=True)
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
                except Exception:
                    print("❌ ERROR creando polígonos")
                    if self.debug_3d:
                        traceback.print_exc()

            # -------------------------
            # Puntos
            # -------------------------
            if puntos:
                try:
                    merge_points_start = time.perf_counter()
                    mesh = self._merge_in_batches(puntos, clean=True)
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
                except Exception:
                    print("❌ ERROR creando puntos")
                    if self.debug_3d:
                        traceback.print_exc()

            self._debug("\n========== FIN EJECUCION CONSULTA ==========")
            summary["success"] = True
            summary["stats"] = dict(stats)
            summary["added_layers"] = len(self.capas) - capas_antes

        finally:
            self.plotter.enable_render = True
            self.plotter.render()
            total_elapsed = time.perf_counter() - total_start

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
                    f"Parseo geoms: {tiempos['parseo_geometrias']:.4f}s | "
                    f"Parseo conos: {tiempos['parseo_conos']:.4f}s"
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
                self._perf(f"Total: {total_elapsed:.4f}s")
                summary["total_time"] = total_elapsed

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
