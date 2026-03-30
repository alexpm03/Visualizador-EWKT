import sys
from PySide6.QtWidgets import (
    QApplication, QListWidgetItem, QMainWindow, QWidget, QVBoxLayout, QLabel,
    QPushButton, QMessageBox, QHBoxLayout, QTextEdit,
    QListWidget, QSlider, QCheckBox, QColorDialog,
    QGroupBox, QToolBar, QWidgetAction, QMenu, QFrame
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from pyvistaqt import QtInteractor

from core.conexionBD import conectar_bd, cerrar_bd
from visualizacion.visor3D import Visor3D


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("TFG - Visor por Consulta SQL")
        self.resize(1700, 1000)
        # ICONOS DE OJO
        self.icon_visible = QIcon("imgs/ojo_abierto.png")
        self.icon_oculto  = QIcon("imgs/ojo_cerrado.png")
        # =========================
        # WIDGET CENTRAL
        # =========================
        self.central_widget = QWidget()
        self.setCentralWidget(self.central_widget)
        self.main_layout = QVBoxLayout(self.central_widget)
        self.main_layout.setContentsMargins(5, 5, 5, 5)
        self.main_layout.setSpacing(5)

        self.setStyleSheet("QGroupBox { font-weight: bold; }")

        # =========================
        # TOOLBAR SUPERIOR
        # =========================
        self.toolbar = QToolBar("Opciones")
        self.addToolBar(Qt.TopToolBarArea, self.toolbar)

        self.btn_visualizacion = QPushButton("Visualización ▼")
        self.toolbar.addWidget(self.btn_visualizacion)

        self.menu_visualizacion = QMenu()
        # Opacidad
        self.slider_opacidad = QSlider(Qt.Horizontal)
        self.slider_opacidad.setRange(0, 100)
        self.slider_opacidad.setValue(100)
        action_opacidad = QWidgetAction(self)
        action_opacidad.setDefaultWidget(self.slider_opacidad)
        self.menu_visualizacion.addAction(action_opacidad)
        # Color
        self.btn_color = QPushButton("Cambiar color")
        action_color = QWidgetAction(self)
        action_color.setDefaultWidget(self.btn_color)
        self.menu_visualizacion.addAction(action_color)
        # Filtros
        self.chk_directo = QCheckBox("Rayos directos")
        self.chk_reflejado = QCheckBox("Rayos reflejados")
        self.chk_difractado = QCheckBox("Rayos difractados")
        for chk in [self.chk_directo, self.chk_reflejado, self.chk_difractado]:
            action_chk = QWidgetAction(self)
            action_chk.setDefaultWidget(chk)
            self.menu_visualizacion.addAction(action_chk)
        self.btn_visualizacion.setMenu(self.menu_visualizacion)

        # =========================
        # PANEL SUPERIOR: IZQUIERDA + VISOR 3D
        # =========================
        self.top_layout = QHBoxLayout()
        self.top_layout.setSpacing(10)
        self.main_layout.addLayout(self.top_layout, 4)

        # ---------- PANEL IZQUIERDO ----------
        self.left_panel = QVBoxLayout()
        self.left_panel.setSpacing(10)

        # SQL
        grupo_sql = QGroupBox("Consulta SQL")
        layout_sql = QVBoxLayout()
        self.sql_input = QTextEdit()
        self.sql_input.setPlaceholderText("SELECT ST_AsEWKT(geom) FROM tabla...")
        self.btn_ejecutar = QPushButton("Ejecutar consulta")
        self.btn_ejecutar.setMinimumHeight(40)
        self.btn_ejecutar.setStyleSheet("""
            QPushButton {
                background-color: #0078d7;
                color: white;
                font-weight: bold;
                border-radius: 8px;
            }
            QPushButton:hover {
                background-color: #2893ff;
            }
        """)
        layout_sql.addWidget(self.sql_input)
        layout_sql.addWidget(self.btn_ejecutar)
        grupo_sql.setLayout(layout_sql)

        # Capas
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

        # ---------- PANEL DERECHO: VISOR 3D ----------
        self.plotter_frame = QFrame()
        self.plotter_layout = QVBoxLayout(self.plotter_frame)
        self.plotter_layout.setContentsMargins(0, 0, 0, 0)

        self.plotter = QtInteractor(self.plotter_frame)
        self.plotter_layout.addWidget(self.plotter)
        self.plotter.add_axes()
        self.top_layout.addWidget(self.plotter_frame, 3)

        # =========================
        # SLIDERS DE CÁMARA
        # =========================
        # Slider vertical a la derecha
        self.slider_cam_z = QSlider(Qt.Vertical, self.plotter_frame)
        self.slider_cam_z.setRange(-100, 100)
        self.slider_cam_z.setValue(0)
        self.slider_cam_z.setGeometry(self.plotter.width()-30, 50, 20, self.plotter.height()-100)
        self.slider_cam_z.setToolTip("Subir/Bajar cámara")
        self.slider_cam_z.valueChanged.connect(self.actualizar_cam_z)

        # Slider horizontal abajo
        self.slider_cam_x = QSlider(Qt.Horizontal, self.plotter_frame)
        self.slider_cam_x.setRange(-100, 100)
        self.slider_cam_x.setValue(0)
        self.slider_cam_x.setGeometry(50, self.plotter.height()-30, self.plotter.width()-100, 20)
        self.slider_cam_x.setToolTip("Mover cámara lateralmente")
        self.slider_cam_x.valueChanged.connect(self.actualizar_cam_x)

        # =========================
        # PANEL INFERIOR: INFORMACIÓN
        # =========================
        self.bottom_info = QGroupBox("Información del objeto")
        layout_info = QVBoxLayout()
        self.info_text = QTextEdit()
        self.info_text.setReadOnly(True)
        layout_info.addWidget(self.info_text)
        self.bottom_info.setLayout(layout_info)
        self.main_layout.addWidget(self.bottom_info, 1)

        # =========================
        # CONEXIÓN BD
        # =========================
        try:
            self.conn = conectar_bd()
        except Exception as e:
            QMessageBox.critical(self, "Error BD", str(e))
            sys.exit(1)

        # =========================
        # VISOR 3D
        # =========================
        self.visor = Visor3D(self.plotter)
        self.visor.set_info_callback(self.mostrar_info)

        # =========================
        # SEÑALES
        # =========================
        self.btn_ejecutar.clicked.connect(self.on_ejecutar)
        self.btn_borrar.clicked.connect(self.on_borrar_capa)
        self.lista_capas.itemClicked.connect(self.on_toggle_capa_click)
        # Elimina o comenta esta línea si existía:
        # self.lista_capas.itemDoubleClicked.connect(self.on_toggle_capa)        
        self.slider_opacidad.valueChanged.connect(self.on_opacidad)
        self.btn_color.clicked.connect(self.on_color)
        self.chk_directo.stateChanged.connect(self.on_filtrar_rayos)
        self.chk_reflejado.stateChanged.connect(self.on_filtrar_rayos)
        self.chk_difractado.stateChanged.connect(self.on_filtrar_rayos)

    # =========================
    # MÉTODOS DE CÁMARA
    # =========================
    def actualizar_cam_x(self, valor):
        cam = self.plotter.camera
        dx = valor/10 - getattr(self, "_last_x", 0)
        cam.position = [cam.position[0] + dx, cam.position[1], cam.position[2]]
        cam.focal_point = [cam.focal_point[0] + dx, cam.focal_point[1], cam.focal_point[2]]
        self._last_x = valor/10
        self.plotter.update()

    def actualizar_cam_z(self, valor):
        cam = self.plotter.camera
        dz = valor/10 - getattr(self, "_last_z", 0)
        cam.position = [cam.position[0], cam.position[1], cam.position[2] + dz]
        cam.focal_point = [cam.focal_point[0], cam.focal_point[1], cam.focal_point[2] + dz]
        self._last_z = valor/10
        self.plotter.update()
    # =========================
    # LÓGICA
    # =========================
    def on_ejecutar(self):
        sql = self.sql_input.toPlainText()
        try:
            capas_antes = len(self.visor.capas)
            self.visor.ejecutar_consulta(sql, self.conn)

            for i in range(capas_antes, len(self.visor.capas)):
                item = QListWidgetItem(f"Capa {i + 1}")
                item.setIcon(self.icon_visible)      # inicialmente visible
                item.setData(Qt.UserRole, True)      # True = visible
                item.setToolTip("Click para mostrar/ocultar capa")
                self.lista_capas.addItem(item)

        except Exception as e:
            QMessageBox.critical(self, "Error", str(e))

    def on_toggle_capa_click(self, item):
        index = self.lista_capas.row(item)
        rect = self.lista_capas.visualItemRect(item)  # Rectángulo del item en la lista
        icon_width = 24  # Ajusta al tamaño real de tus iconos
        # Posición global del click
        from PySide6.QtGui import QCursor
        click_pos = self.lista_capas.mapFromGlobal(QCursor.pos())

        # Solo si el click fue sobre el icono
        if click_pos.x() - rect.x() <= icon_width:
            visible = item.data(Qt.UserRole)
            visible = not visible
            item.setData(Qt.UserRole, visible)

            if visible:
                item.setIcon(self.icon_visible)
            else:
                item.setIcon(self.icon_oculto)

            self.visor.toggle_capa(index)
            
    def on_toggle_capa(self):
        index = self.lista_capas.currentRow()
        self.visor.toggle_capa(index)

    def on_opacidad(self, valor):
        index = self.capa_seleccionada()
        if index is None:
            return
        self.visor.cambiar_opacidad(index, valor)

    def on_color(self):
        index = self.capa_seleccionada()
        if index is None:
            return
        color = QColorDialog.getColor()
        if color.isValid():
            self.visor.cambiar_color(index, color)

    def on_borrar_capa(self):
        index = self.capa_seleccionada()
        if index is None:
            return
        self.visor.borrar_capa(index)
        self.lista_capas.takeItem(index)
        
    def on_filtrar_rayos(self):
        self.visor.filtrar_rayos(
            self.chk_directo.isChecked(),
            self.chk_reflejado.isChecked(),
            self.chk_difractado.isChecked()
        )

    # =========================
    # FUNCIONES DE SEGURIDAD DE CAPA
    # =========================
    def capa_seleccionada(self):
        index = self.lista_capas.currentRow()
        if index < 0:
            QMessageBox.warning(self, "Aviso", "Selecciona una capa primero")
            return None
        return index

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