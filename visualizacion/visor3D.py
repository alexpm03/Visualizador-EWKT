# visor3D.py
import numpy as np
import pyvista as pv
import traceback
from PySide6.QtWidgets import QMessageBox

from visualizacion.rayos import clasificar_rayo, crear_mesh_lineas
from visualizacion.capas import Capa
from core.parser_shapely import parse_ewkt_shapely as parse_ewkt
from core.parser_cono import parsear_conos_keller_debug  # parser unificado para edge1 y keller

class Visor3D:
    def __init__(self, plotter):
        self.plotter = plotter
        self.capas = []

        self.grid_actor = None
        self.grid_visible = False
        self.picking_enabled = False
        self.modo = "rotacion"

    # ---------------------------------------------------
    # CONSULTA PRINCIPAL
    # ---------------------------------------------------
    def ejecutar_consulta(self, sql_query: str, conn, sql_conos: str = None, height=10, resolution=60):
        """
        Ejecuta consultas SQL:
        - sql_geoms: geometrías normales (rayos, polígonos, puntos)
        - sql_conos: conos de Keller (opcional)
        """
        if not sql_query.strip():
            raise ValueError("La consulta SQL está vacía")

        try:
            print("\n========== DEBUG CONSULTA ==========")
            print("SQL:", sql_query)

            cur = conn.cursor()
            cur.execute(sql_query)
            resultados = cur.fetchall()
            cur.close()

            print("Filas obtenidas:", len(resultados))
            print("Primeras filas:", resultados[:3])

        except Exception as e:
            print("❌ ERROR ejecutando query")
            traceback.print_exc()
            return

        self.plotter.enable_render = False

        # Contenedores
        polys = []
        puntos = []
        rayos = {"directo": [], "reflejado": [], "difractado": []}

        
        # -------------------------
        # Procesar fila por fila
        # -------------------------
        meshes_conos = []  # Contenedor para todos los conos de esta consulta

        for i, fila in enumerate(resultados):
            try:
                print(f"\n--- Fila {i} ---")
                print("Contenido:", fila)
                valor = fila[0]

                if isinstance(valor, str) and valor.startswith("(010F"):
                    # Parece un cono
                    print("✅ Detectado cono")
                    try:
                        vertex, axis, theta = parsear_conos_keller_debug(valor)
                        print(f"Fila {i} -> Vertex: {vertex}, Axis: {axis}, Theta: {theta}")

                        # Parámetros seguros
                        height_cono = height
                        epsilon = 1e-3  # radio mínimo visible
                        radius = max(height_cono * abs(np.tan(theta)), epsilon)

                        # Crear mesh del cono y añadirlo a la lista
                        mesh_cono = pv.Cone(
                            center=vertex,
                            direction=axis,
                            height=height_cono,
                            radius=radius,
                            resolution=resolution
                        )
                        meshes_conos.append(mesh_cono)

                    except Exception as e:
                        print("❌ ERROR procesando este cono")
                        traceback.print_exc()

                else:
                    # Geometría normal
                    print("✅ Detectada geometría normal")
                    geoms = parse_ewkt(valor)
                    print("Geometrías parseadas:", geoms)

                    # Aquí continúa el procesamiento normal de POLYGON, LINESTRING, POINT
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

            except Exception as e:
                print(f"❌ ERROR procesando fila {i}")
                traceback.print_exc()

        # -------------------------
        # Una vez procesadas todas las filas, unir todos los conos en un solo mesh
        # -------------------------
        if meshes_conos:
            try:
                mesh_final = pv.merge(meshes_conos)
                actor = self.plotter.add_mesh(mesh_final, color="cyan", opacity=0.5)
                self.capas.append(Capa("CONE", actor, sql_query))
                print("✅ Todos los conos de la consulta añadidos en una sola capa")
            except Exception as e:
                print("❌ ERROR uniendo todos los conos")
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
                    actores_rayos[tipo] = self.plotter.add_mesh(
                        mesh, color=colores[tipo], line_width=2
                    )
                else:
                    actores_rayos[tipo] = None
            except Exception:
                print("❌ ERROR creando mesh de rayos")
                traceback.print_exc()

        if any(actores_rayos.values()):
            self.capas.append(Capa("LINESTRING", actores_rayos, sql_query))

        # -------------------------
        # Polígonos
        # -------------------------
        if polys:
            try:
                mesh = pv.merge(polys)
                mesh.clean(inplace=True)
                actor = self.plotter.add_mesh(mesh, color="red", opacity=0.9)
                self.capas.append(Capa("POLYGON", actor, sql_query))
            except Exception:
                print("❌ ERROR creando polígonos")
                traceback.print_exc()

        # -------------------------
        # Puntos
        # -------------------------
        if puntos:
            try:
                mesh = pv.merge(puntos)
                mesh.clean(inplace=True)
                actor = self.plotter.add_mesh(mesh, color="green", point_size=10)
                self.capas.append(Capa("POINT", actor, sql_query))
            except Exception:
                print("❌ ERROR creando puntos")
                traceback.print_exc()

        print("\n========== FIN EJECUCION CONSULTA ==========")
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
        if index < 0:
            return
        self.capas[index].set_opacidad(valor / 100)
        self.plotter.render()

    def cambiar_color(self, index, color):
        if index < 0:
            return
        self.capas[index].set_color(color)
        self.plotter.render()

    def borrar_capa(self, index):
        if index < 0:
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

    # -------------------------
    # MODO ROTACIÓN
    # -------------------------
    def activar_modo_rotacion(self):
        if self.modo == "rotacion":
            print("⚠ Ya estás en modo rotación")
            return
        self.modo = "rotacion"
        self.plotter.disable_picking()
        self.plotter.interactor.SetInteractorStyle(
            pv._vtk.vtkInteractorStyleTrackballCamera()
        )
        print("Modo rotación activado")

    # -------------------------
    # MODO SELECCIÓN
    # -------------------------
    def activar_modo_seleccion(self):
        if self.modo == "seleccion":
            print("⚠ Ya estás en modo selección")
            return
        self.modo = "seleccion"
        self.plotter.interactor.SetInteractorStyle(
            pv._vtk.vtkInteractorStyleImage()
        )
        self.plotter.enable_point_picking(
            callback=self._callback_picking,
            show_message=False,
            left_clicking=True
        )
        print("Modo selección activado")

    # -------------------------
    # CALLBACK DEL PICKING
    # -------------------------
    def _callback_picking(self, picked):
        if self.modo != "seleccion":
            return
        print("Punto seleccionado:", picked)