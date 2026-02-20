# ui_main.py
import sys
from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QLabel,
    QPushButton, QMessageBox, QHBoxLayout, QTextEdit,
    QListWidget, QSlider, QCheckBox
)
from pyvistaqt import QtInteractor
from PySide6.QtCore import Qt


# Funciones externas
from conexionBD import conectar_bd, cerrar_bd
from visualizacion import VisualizacionManager


"""
SELECT ST_AsEWKT(geom)
FROM facets;

SELECT ST_AsEWKT(geom)
FROM facets
WHERE figid = 1;

SELECT ST_AsEWKT(geom)
FROM facets
WHERE figid IN (1,2,3);

SELECT ST_AsEWKT(ray)
FROM rayos
WHERE ray IS NOT NULL;

SELECT ST_AsEWKT(st_makeline)
FROM final_rayos
WHERE pointid BETWEEN 1 AND 400;

SELECT ST_AsEWKT(st_makeline)
FROM final_rayos
WHERE pointid = 20
LIMIT 5;

SELECT ST_AsEWKT(ST_Union(geom))
FROM facets;

SELECT ST_AsEWKT(
    ST_Buffer(
        ST_SetSRID(ST_MakePoint(x, y, 0), 0),
        0.05
    )
)
FROM generate_series(0,50) AS x,
     generate_series(0,50) AS y;

"""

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
        self.capas = []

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
        self.sql_input.setPlaceholderText("Ejemplo:\nSELECT ST_AsEWKT(geom) FROM facets WHERE figid = 1;")

        self.btn_ejecutar = QPushButton("Ejecutar consulta")
        self.btn_grid = QPushButton("Mostrar / ocultar referencia")
        self.btn_borrar = QPushButton("Borrar figura")
        self.lista_capas = QListWidget()
        self.btn_color = QPushButton("Cambiar color")
        self.slider_opacidad = QSlider(Qt.Horizontal)
        self.slider_opacidad.setRange(0, 100)
        self.slider_opacidad.setValue(100)  # opaco por defecto
        self.slider_opacidad.setToolTip("Opacidad de la capa seleccionada")
        self.chk_directo = QCheckBox("Rayos directos") 
        self.chk_reflejado = QCheckBox("Rayos reflejados") 
        self.chk_difractado = QCheckBox("Rayos difractados")

        self.chk_directo.setChecked(True) 
        self.chk_reflejado.setChecked(True) 
        self.chk_difractado.setChecked(True)
        

        self.left_panel.addWidget(self.label)
        self.left_panel.addWidget(self.sql_input)
        self.left_panel.addWidget(self.btn_ejecutar)
        self.left_panel.addWidget(self.lista_capas)
        self.main_layout.addLayout(self.left_panel, 1)
        self.left_panel.addWidget(self.btn_color)
        self.left_panel.addWidget(self.slider_opacidad)
        self.left_panel.addWidget(self.chk_directo)
        self.left_panel.addWidget(self.chk_reflejado)
        self.left_panel.addWidget(self.chk_difractado)
        self.left_panel.addWidget(self.btn_grid)
        self.left_panel.addWidget(self.btn_borrar)


        # -------------------------
        # Panel derecho (visor PyVista)
        # -------------------------
        self.plotter_widget = QtInteractor(self)
        self.main_layout.addWidget(self.plotter_widget, 3)
        self.plotter_widget.add_axes()

        # -------------------------
        # Conexión BD
        # -------------------------
        try:
            self.conn = conectar_bd()
        except Exception as e:
            QMessageBox.critical(self, "Error BD", str(e))
            sys.exit(1)

        # ------------------------------
        # VISUALIZACION MANAGER
        # ------------------------------
        self.visual = VisualizacionManager(self)

        # -------------------------
        # Conexión botones
        # -------------------------
        self.btn_ejecutar.clicked.connect(self.visual.ejecutar_consulta)
        self.btn_grid.clicked.connect(self.visual.toggle_grid)
        self.btn_borrar.clicked.connect(self.visual.borrar_capa)
        self.lista_capas.itemDoubleClicked.connect(self.visual.toggle_capa)
        self.btn_color.clicked.connect(self.visual.cambiar_color_capa)
        self.slider_opacidad.valueChanged.connect(self.visual.cambiar_opacidad_capa)
        self.chk_directo.stateChanged.connect(self.visual.actualizar_filtro_tipos)
        self.chk_reflejado.stateChanged.connect(self.visual.actualizar_filtro_tipos)
        self.chk_difractado.stateChanged.connect(self.visual.actualizar_filtro_tipos)


    # -------------------------
    # Ejecutar consulta SQL
    # -------------------------
    def closeEvent(self, event):
        cerrar_bd(self.conn)
        event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    win = MainWindow()
    win.show()
    sys.exit(app.exec())