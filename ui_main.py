# ui_main.py
import sys
from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QLabel,
    QPushButton, QMessageBox, QHBoxLayout, QTextEdit
)
from pyvistaqt import QtInteractor
import numpy as np
import pyvista as pv

# Funciones externas
from conexionBD import conectar_bd, cerrar_bd
from visualizacion import parse_ewkt


class MainWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("TFG - Visor por Consulta SQL")
        self.resize(1200, 700)

        # -------------------------
        # Variables de control
        # -------------------------
        self.grid_actor = None
        self.grid_on = False

        # -------------------------
        # Layout principal
        # -------------------------
        self.main_layout = QHBoxLayout()
        self.setLayout(self.main_layout)

        # -------------------------
        # Panel izquierdo (Consola SQL)
        # -------------------------
        self.left_panel = QVBoxLayout()

        self.label = QLabel("Escribe tu consulta SQL (debe devolver ST_AsEWKT):")
        self.sql_input = QTextEdit()
        self.sql_input.setPlaceholderText(
            "Ejemplo:\nSELECT ST_AsEWKT(geom) FROM facets WHERE figid = 1;"
        )

        self.btn_ejecutar = QPushButton("Ejecutar consulta")
        self.btn_grid = QPushButton("Mostrar / ocultar referencia")

        self.left_panel.addWidget(self.label)
        self.left_panel.addWidget(self.sql_input)
        self.left_panel.addWidget(self.btn_ejecutar)
        self.left_panel.addWidget(self.btn_grid)

        self.main_layout.addLayout(self.left_panel, 1)

        # -------------------------
        # Panel derecho (visor PyVista)
        # -------------------------
        self.plotter_widget = QtInteractor(self)
        self.main_layout.addWidget(self.plotter_widget, 3)
        self.plotter_widget.add_axes()

        # -------------------------
        # Conexión botones
        # -------------------------
        self.btn_ejecutar.clicked.connect(self.ejecutar_consulta)
        self.btn_grid.clicked.connect(self.toggle_grid)

        # -------------------------
        # Conexión BD
        # -------------------------
        try:
            self.conn = conectar_bd()
        except Exception as e:
            QMessageBox.critical(self, "Error BD", str(e))
            sys.exit(1)

    # -------------------------
    # Ejecutar consulta SQL
    # -------------------------
    def ejecutar_consulta(self):

        consulta = self.sql_input.toPlainText().strip()

        if not consulta:
            QMessageBox.warning(self, "Consulta vacía", "Escribe una consulta SQL.")
            return

        try:
            cur = self.conn.cursor()
            cur.execute(consulta)
            resultados = cur.fetchall()
            cur.close()

            # 🚀 Desactivar render temporalmente
            self.plotter_widget.enable_render = False

            # Limpiar visor
            self.plotter_widget.clear()
            self.plotter_widget.add_axes()

            for (geom_ewkt,) in resultados:

                geoms = parse_ewkt(geom_ewkt)

                for geom_type, points in geoms:

                    if not points:
                        continue

                    pts = np.array(points)

                    if geom_type == "POLYGON":
                        faces = [len(pts)] + list(range(len(pts)))
                        mesh = pv.PolyData(pts, faces)
                        self.plotter_widget.add_mesh(
                            mesh,
                            color="lightgrey",
                            opacity=0.7
                        )

                    elif geom_type == "LINESTRING":
                        self.plotter_widget.add_lines(
                            pts,
                            color="blue",
                            width=2
                        )

                    elif geom_type == "POINT":
                        self.plotter_widget.add_points(
                            pts,
                            color="red",
                            point_size=10
                        )

            # 🚀 Reactivar render y renderizar una sola vez
            self.plotter_widget.enable_render = True
            self.plotter_widget.render()

        except Exception as e:
            QMessageBox.critical(self, "Error en consulta", str(e))


    # -------------------------
    # Toggle malla de referencia
    # -------------------------
    def toggle_grid(self):

        if self.grid_actor is not None:
            self.grid_on = not self.grid_on
            self.grid_actor.SetVisibility(self.grid_on)

        else:
            self.grid_actor = self.plotter_widget.show_bounds(
                grid='front',
                location='outer',
                all_edges=True,
                xtitle='X',
                ytitle='Y',
                ztitle='Z'
            )
            self.grid_on = True

        self.plotter_widget.render()

    # -------------------------
    # Cerrar BD al salir
    # -------------------------
    def closeEvent(self, event):
        cerrar_bd(self.conn)
        event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    win = MainWindow()
    win.show()
    sys.exit(app.exec())
