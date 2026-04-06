# visor3D.py
import io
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
        self.picking_enabled = False
        self.actor_info = {}
        self.info_callback = None

        self.db_config = db_config or {}
        self.debug_3d = bool(self.db_config.get("debug_3d", False))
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

        try:
            self._debug("\n========== DEBUG CONSULTA ==========")
            self._debug("SQL:", sql_query)

            cur = conn.cursor()
            cur.execute(sql_query)
            resultados = cur.fetchall()
            cur.close()

            self._debug("Filas obtenidas:", len(resultados))
            if self.debug_3d:
                self._debug("Primeras filas:", resultados[:3])

        except Exception:
            print("❌ ERROR ejecutando query")
            traceback.print_exc()
            return

        self.plotter.enable_render = False

        try:
            polys = []
            puntos = []
            rayos = {"directo": [], "reflejado": [], "difractado": []}
            meshes_conos = []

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

                        vertex, axis, theta = self._parsear_cono(valor)
                        self._debug(f"Fila {i} -> Vertex: {vertex}, Axis: {axis}, Theta: {theta}")

                        height_cono = height
                        radius = height_cono * np.tan(abs(theta))
                        center = vertex + axis * (height_cono / 2)

                        mesh_cono = pv.Cone(
                            center=center,
                            direction=-axis,
                            height=height_cono,
                            radius=radius,
                            resolution=resolution
                        )
                        meshes_conos.append(mesh_cono)

                        self._debug(
                            f"Fila {i} -> Cono creado con centro {center}, "
                            f"dirección {axis}, altura {height_cono} y radio {radius}"
                        )
                    else:
                        self._debug("✅ Detectada geometría normal")
                        geoms = parse_ewkt(valor)

                        if self.debug_3d:
                            self._debug("Geometrías parseadas:", geoms)

                        for tipo, pts in geoms:
                            if not pts:
                                continue

                            pts = np.array(pts)

                            if tipo == "POLYGON" and len(pts) >= 3:
                                faces = [len(pts)] + list(range(len(pts)))
                                polys.append(pv.PolyData(pts, faces))

                            elif tipo == "LINESTRING" and len(pts) >= 2:
                                clase = clasificar_rayo(pts)
                                rayos[clase].append(pts)

                            elif tipo == "POINT":
                                puntos.append(pv.PolyData(pts))

                except Exception:
                    print(f"❌ ERROR procesando fila {i}")
                    if self.debug_3d:
                        traceback.print_exc()

            # -------------------------
            # Conos
            # -------------------------
            if meshes_conos:
                try:
                    mesh_final = self._merge_in_batches(meshes_conos, clean=False)
                    if mesh_final is not None:
                        actor = self.plotter.add_mesh(mesh_final, color="cyan", opacity=0.5)
                        self.actor_info[actor] = {
                            "Tipo": "CONE",
                            "Cantidad": len(meshes_conos),
                            "Altura": height
                        }
                        self.capas.append(Capa("CONE", actor, sql_query))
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
                    mesh = crear_mesh_lineas(lista)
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
                self.capas.append(Capa("LINESTRING", actores_rayos, sql_query))

            # -------------------------
            # Polígonos
            # -------------------------
            if polys:
                try:
                    mesh = self._merge_in_batches(polys, clean=True)
                    if mesh is not None:
                        actor = self.plotter.add_mesh(mesh, color="red", opacity=0.9)
                        self.actor_info[actor] = {
                            "Tipo": "POLYGON",
                            "n de vértices": mesh.n_points
                        }
                        self.capas.append(Capa("POLYGON", actor, sql_query))
                except Exception:
                    print("❌ ERROR creando polígonos")
                    if self.debug_3d:
                        traceback.print_exc()

            # -------------------------
            # Puntos
            # -------------------------
            if puntos:
                try:
                    mesh = self._merge_in_batches(puntos, clean=True)
                    if mesh is not None:
                        actor = self.plotter.add_mesh(mesh, color="green", point_size=10)
                        self.actor_info[actor] = {
                            "Tipo": "POINT",
                            "n de vértices": mesh.n_points
                        }
                        self.capas.append(Capa("POINT", actor, sql_query))
                except Exception:
                    print("❌ ERROR creando puntos")
                    if self.debug_3d:
                        traceback.print_exc()

            self._debug("\n========== FIN EJECUCION CONSULTA ==========")

        finally:
            self.plotter.enable_render = True
            self.plotter.render()

    # ---------------------------------------------------
    # GRID
    # ---------------------------------------------------
    def toggle_grid(self):
        if self.grid_actor is None:
            self.grid_actor = self.plotter.show_bounds(
                grid="front", location="outer", all_edges=True
            )
            self.grid_visible = True
        else:
            self.grid_visible = not self.grid_visible
            self.grid_actor.SetVisibility(self.grid_visible)
        self.plotter.render()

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
