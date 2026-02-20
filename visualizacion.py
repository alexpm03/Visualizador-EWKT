

import numpy as np
import pyvista as pv
from PySide6.QtWidgets import QMessageBox, QColorDialog
from parser import parse_ewkt


class VisualizacionManager:

    def __init__(self, main_window):
        self.main = main_window   # referencia al MainWindow

    # ---------------------------------------------------
    # Ejecutar consulta
    # ---------------------------------------------------
    def ejecutar_consulta(self):

        consulta = self.main.sql_input.toPlainText().strip()

        if not consulta:
            QMessageBox.warning(self.main, "Consulta vacía", "Escribe una consulta SQL.")
            return

        try:
            cur = self.main.conn.cursor()
            cur.execute(consulta)
            resultados = cur.fetchall()
            cur.close()

            self.main.plotter_widget.enable_render = False
            self.main.plotter_widget.add_axes()

            meshes_polygons = []
            meshes_lines = []
            meshes_points = []

            for (geom_ewkt,) in resultados:

                geoms = parse_ewkt(geom_ewkt)

                for geom_type, points in geoms:
                    if not points:
                        continue

                    pts = np.array(points)

                    if geom_type == "POLYGON":
                        if len(pts) < 3:
                            continue
                        faces = [len(pts)] + list(range(len(pts)))
                        mesh = pv.PolyData(pts, faces)
                        meshes_polygons.append(mesh)

                    elif geom_type == "LINESTRING":
                        if len(pts) < 2:
                            continue
                        mesh = pv.PolyData(pts)
                        lines = np.empty((len(pts) - 1, 3), dtype=int)
                        for i in range(len(pts) - 1):
                            lines[i] = [2, i, i + 1]
                        mesh.lines = lines.flatten()
                        meshes_lines.append(mesh)

                    elif geom_type == "POINT":
                        mesh = pv.PolyData(pts)
                        meshes_points.append(mesh)

            # POLYGONS
            if meshes_polygons:
                figura = pv.merge(meshes_polygons)
                figura.clean(inplace=True)

                actor = self.main.plotter_widget.add_mesh(
                    figura, color="red", opacity=0.9
                )

                self._guardar_capa(consulta, figura, actor, "POLYGON")

            # LINES
            if meshes_lines:
                figura = pv.merge(meshes_lines)
                figura.clean(inplace=True)

                actor = self.main.plotter_widget.add_mesh(
                    figura, color="blue", line_width=2
                )

                self._guardar_capa(consulta, figura, actor, "LINESTRING")

            # POINTS
            if meshes_points:
                figura = pv.merge(meshes_points)
                figura.clean(inplace=True)

                actor = self.main.plotter_widget.add_mesh(
                    figura, color="green", point_size=10
                )

                self._guardar_capa(consulta, figura, actor, "POINT")

            self.main.plotter_widget.enable_render = True
            self.main.plotter_widget.render()

        except Exception as e:
            QMessageBox.critical(self.main, "Error en consulta", str(e))

    
    def clasificar_rayo(self, pts):
        n = len(pts)
        if n == 2:
            return "directo"
        elif n == 3:
            return "reflejado"
        else:
            return "difractado"

    def actualizar_filtro_tipos(self):
        mostrar_directo = self.main.chk_directo.isChecked()
        mostrar_reflejado = self.main.chk_reflejado.isChecked()
        mostrar_difractado = self.main.chk_difractado.isChecked()

        for capa in self.main.capas:

            # Si no es un rayo, no se filtra
            if capa["tipo_rayo"] is None:
                continue

            tipo = capa["tipo_rayo"]

            visible = (
                (tipo == "directo" and mostrar_directo) or
                (tipo == "reflejado" and mostrar_reflejado) or
                (tipo == "difractado" and mostrar_difractado)
            )

            capa["actor"].SetVisibility(visible)

        self.main.plotter_widget.render()

    # ---------------------------------------------------
    # Guardar capa
    # ---------------------------------------------------
    def _guardar_capa(self, consulta, mesh, actor, tipo):

        # Clasificar solo si es un rayo (LINESTRING)
        if tipo == "LINESTRING":
            pts = mesh.points
            tipo_rayo = self.clasificar_rayo(pts)
        else:
            tipo_rayo = None  # No es un rayo

        capa = {
            "sql": consulta,
            "mesh": mesh,
            "actor": actor,
            "visible": True,
            "tipo": tipo,
            "tipo_rayo": tipo_rayo
        }

        self.main.capas.append(capa)
        self.main.lista_capas.addItem(f"Consulta {len(self.main.capas)}")

    # ---------------------------------------------------
    # Toggle grid
    # ---------------------------------------------------
    def toggle_grid(self):

        if self.main.grid_actor is not None:
            self.main.grid_on = not self.main.grid_on
            self.main.grid_actor.SetVisibility(self.main.grid_on)

        else:
            self.main.grid_actor = self.main.plotter_widget.show_bounds(
                grid='front',
                location='outer',
                all_edges=True,
                xtitle='X',
                ytitle='Y',
                ztitle='Z'
            )
            self.main.grid_on = True

        self.main.plotter_widget.render()

    # ---------------------------------------------------
    # Toggle capa
    # ---------------------------------------------------
    def toggle_capa(self):

        index = self.main.lista_capas.currentRow()
        if index < 0:
            return

        capa = self.main.capas[index]
        capa["visible"] = not capa["visible"]
        capa["actor"].SetVisibility(capa["visible"])

        self.main.plotter_widget.render()

    def cambiar_opacidad_capa(self, valor):
        index = self.main.lista_capas.currentRow()
        if index < 0:
            return  # No hay capa seleccionada

        capa = self.main.capas[index]

        # Convertir 0–100 a 0.0–1.0
        opacidad = valor / 100.0

        # Guardar opacidad en la capa
        capa["opacidad"] = opacidad

        # Aplicar opacidad al actor
        capa["actor"].GetProperty().SetOpacity(opacidad)

        # Refrescar la vista
        self.main.plotter_widget.render()


    # ---------------------------------------------------
    # Cambiar color
    # ---------------------------------------------------
    def cambiar_color_capa(self):

        index = self.main.lista_capas.currentRow()
        if index < 0:
            return

        color = QColorDialog.getColor()
        if not color.isValid():
            return

        r = color.red() / 255
        g = color.green() / 255
        b = color.blue() / 255

        capa = self.main.capas[index]
        capa["actor"].GetProperty().SetColor(r, g, b)

        self.main.plotter_widget.render()

    # ---------------------------------------------------
    # Borrar capa
    # ---------------------------------------------------
    def borrar_capa(self):

        index = self.main.lista_capas.currentRow()

        if index < 0:
            QMessageBox.warning(self.main, "Aviso", "Selecciona una capa para borrar.")
            return

        capa = self.main.capas[index]

        self.main.plotter_widget.remove_actor(capa["actor"])
        self.main.capas.pop(index)
        self.main.lista_capas.takeItem(index)

        self.main.plotter_widget.render()
