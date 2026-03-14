import numpy as np
import pyvista as pv
from PySide6.QtWidgets import QMessageBox

#from core.parser import parse_ewkt
from visualizacion.rayos import clasificar_rayo, crear_mesh_lineas
from visualizacion.capas import Capa
from core.parser_shapely import parse_ewkt_shapely as parse_ewkt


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
    def ejecutar_consulta(self, sql: str, conn):
        if not sql.strip():
            raise ValueError("La consulta SQL está vacía")

        try:
            cur = conn.cursor()
            cur.execute(sql)
            resultados = cur.fetchall()
            cur.close()
        except Exception as e:
            raise RuntimeError(str(e))

        self.plotter.enable_render = False

        polys = []
        puntos = []

        rayos = {
            "directo": [],
            "reflejado": [],
            "difractado": []
        }

        # -------------------------
        # Procesar resultados
        # -------------------------
        for (ewkt,) in resultados:
            geoms = parse_ewkt(ewkt)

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

        # -------------------------
        # Rayos
        # -------------------------
        actores_rayos = {}
        colores = {
            "directo": "green",
            "reflejado": "yellow",
            "difractado": "red"
        }

        for tipo, lista in rayos.items():
            mesh = crear_mesh_lineas(lista)
            if mesh:
                actores_rayos[tipo] = self.plotter.add_mesh(
                    mesh,
                    color=colores[tipo],
                    line_width=2
                )
            else:
                actores_rayos[tipo] = None

        if any(actores_rayos.values()):
            capa = Capa("LINESTRING", actores_rayos, sql)
            self.capas.append(capa)

        # -------------------------
        # Polígonos
        # -------------------------
        if polys:
            mesh = pv.merge(polys)
            mesh.clean(inplace=True)

            actor = self.plotter.add_mesh(mesh, color="red", opacity=0.9)
            self.capas.append(Capa("POLYGON", actor, sql))

        # -------------------------
        # Puntos
        # -------------------------
        if puntos:
            mesh = pv.merge(puntos)
            mesh.clean(inplace=True)

            actor = self.plotter.add_mesh(mesh, color="green", point_size=10)
            self.capas.append(Capa("POINT", actor, sql))

        self.plotter.enable_render = True
        self.plotter.render()

    # ---------------------------------------------------
    # GRID
    # ---------------------------------------------------
    def toggle_grid(self):
        if self.grid_actor is None:
            self.grid_actor = self.plotter.show_bounds(
                grid="front",
                location="outer",
                all_edges=True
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
        # Aquí luego añadiremos:
        # - identificar el rayo
        # - resaltar el rayo
        # - mostrar información