import sys
from PySide6.QtWidgets import (
    QApplication, QListWidgetItem, QMainWindow, QWidget, QVBoxLayout, QLabel,
    QPushButton, QMessageBox, QHBoxLayout, QTextEdit,
    QListWidget, QSlider, QCheckBox, QColorDialog,
    QGroupBox, QToolBar, QWidgetAction, QMenu, QFrame
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QCursor
from pyvistaqt import QtInteractor

from core.conexionBD import conectar_bd, cerrar_bd
from visualizacion.visor3D import Visor3D
from interfaz.funciones_ui import FuncionesUI


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("TFG - Visor por Consulta SQL")
        self.resize(1700, 1000)

        self.icon_visible = QIcon("imgs/ojo_abierto.png")
        self.icon_oculto = QIcon("imgs/ojo_cerrado.png")

        # =========================
        # CENTRAL
        # =========================
        self.central_widget = QWidget()
        self.setCentralWidget(self.central_widget)
        self.main_layout = QVBoxLayout(self.central_widget)

        self.setStyleSheet("QGroupBox { font-weight: bold; }")

        # =========================
        # TOOLBAR
        # =========================
        self.toolbar = QToolBar("Opciones")
        self.addToolBar(Qt.TopToolBarArea, self.toolbar)

        self.btn_visualizacion = QPushButton("Visualización ▼")
        self.toolbar.addWidget(self.btn_visualizacion)

        self.menu_visualizacion = QMenu()

        self.slider_opacidad = QSlider(Qt.Horizontal)
        action_opacidad = QWidgetAction(self)
        action_opacidad.setDefaultWidget(self.slider_opacidad)
        self.menu_visualizacion.addAction(action_opacidad)

        self.btn_color = QPushButton("Cambiar color")
        action_color = QWidgetAction(self)
        action_color.setDefaultWidget(self.btn_color)
        self.menu_visualizacion.addAction(action_color)

        self.chk_directo = QCheckBox("Rayos directos")
        self.chk_reflejado = QCheckBox("Rayos reflejados")
        self.chk_difractado = QCheckBox("Rayos difractados")

        for chk in [self.chk_directo, self.chk_reflejado, self.chk_difractado]:
            action = QWidgetAction(self)
            action.setDefaultWidget(chk)
            self.menu_visualizacion.addAction(action)

        self.btn_visualizacion.setMenu(self.menu_visualizacion)

        # =========================
        # LAYOUT SUPERIOR
        # =========================
        self.top_layout = QHBoxLayout()
        self.main_layout.addLayout(self.top_layout)

        # ---------- IZQUIERDA ----------
        self.left_panel = QVBoxLayout()

        grupo_sql = QGroupBox("Consulta SQL")
        layout_sql = QVBoxLayout()

        self.sql_input = QTextEdit()
        self.btn_ejecutar = QPushButton("Ejecutar consulta")

        layout_sql.addWidget(self.sql_input)
        layout_sql.addWidget(self.btn_ejecutar)
        grupo_sql.setLayout(layout_sql)

        grupo_capas = QGroupBox("Capas")
        layout_capas = QVBoxLayout()

        self.lista_capas = QListWidget()
        self.btn_borrar = QPushButton("Borrar capa")

        layout_capas.addWidget(self.lista_capas)
        layout_capas.addWidget(self.btn_borrar)
        grupo_capas.setLayout(layout_capas)

        self.left_panel.addWidget(grupo_sql)
        self.left_panel.addWidget(grupo_capas)
        self.left_panel.addStretch()

        self.top_layout.addLayout(self.left_panel, 1)

        # ---------- VISOR ----------
        self.plotter_frame = QFrame()

        frame_layout = QVBoxLayout(self.plotter_frame)
        h_layout = QHBoxLayout()

        self.plotter = QtInteractor(self.plotter_frame)
        self.plotter.add_axes()

        # sliders
        self.slider_cam_z = QSlider(Qt.Vertical)
        self.slider_cam_x = QSlider(Qt.Horizontal)

        h_layout.addWidget(self.plotter)
        h_layout.addWidget(self.slider_cam_z)

        frame_layout.addLayout(h_layout)
        frame_layout.addWidget(self.slider_cam_x)

        self.top_layout.addWidget(self.plotter_frame, 3)

        # =========================
        # INFO
        # =========================
        self.info_text = QTextEdit()
        self.info_text.setReadOnly(True)
        self.main_layout.addWidget(self.info_text)

        # =========================
        # BACKEND
        # =========================
        self.conn = conectar_bd()
        self.visor = Visor3D(self.plotter)
        self.visor.set_info_callback(self.mostrar_info)

        self.funciones = FuncionesUI(
            self.visor,
            self.lista_capas,
            self.icon_visible,
            self.icon_oculto,
            self
        )

        # =========================
        # SEÑALES
        # =========================
        self.btn_ejecutar.clicked.connect(self.on_ejecutar)
        self.btn_borrar.clicked.connect(lambda: self.funciones.borrar_capa(self.funciones.capa_seleccionada()))

        self.lista_capas.itemClicked.connect(self.on_toggle_capa_click)

        self.slider_opacidad.valueChanged.connect(lambda v: self.funciones.cambiar_opacidad(v))
        self.btn_color.clicked.connect(lambda: self.funciones.cambiar_color(QColorDialog.getColor()))

        self.chk_directo.stateChanged.connect(self.on_filtrar)
        self.chk_reflejado.stateChanged.connect(self.on_filtrar)
        self.chk_difractado.stateChanged.connect(self.on_filtrar)

        self.slider_cam_x.valueChanged.connect(lambda v: self.funciones.actualizar_cam_x(self.plotter, v))
        self.slider_cam_z.valueChanged.connect(lambda v: self.funciones.actualizar_cam_z(self.plotter, v))

    # =========================
    # EVENTOS
    # =========================
    def on_toggle_capa_click(self, item):
        rect = self.lista_capas.visualItemRect(item)
        click_pos = self.lista_capas.mapFromGlobal(QCursor.pos())

        if click_pos.x() - rect.x() <= 24:
            self.funciones.toggle_capa_click(item)

    def on_filtrar(self):
        self.funciones.filtrar_rayos(
            self.chk_directo.isChecked(),
            self.chk_reflejado.isChecked(),
            self.chk_difractado.isChecked()
        )

    def on_ejecutar(self):
        sql = self.sql_input.toPlainText()
        capas_antes = len(self.visor.capas)

        self.visor.ejecutar_consulta(sql, self.conn)

        for i in range(capas_antes, len(self.visor.capas)):
            self.funciones.agregar_capa(f"Capa {i+1}")

    def mostrar_info(self, texto):
        self.info_text.setText(texto)

    def closeEvent(self, event):
        cerrar_bd(self.conn)
        event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    win = MainWindow()
    win.show()
    sys.exit(app.exec())