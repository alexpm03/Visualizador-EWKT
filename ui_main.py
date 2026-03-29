import sys
from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QLabel,
    QPushButton, QMessageBox, QHBoxLayout, QTextEdit,
    QListWidget, QSlider, QCheckBox, QColorDialog,
    QGroupBox
)
from PySide6.QtCore import Qt
from pyvistaqt import QtInteractor

from core.conexionBD import conectar_bd, cerrar_bd
from visualizacion.visor3D import Visor3D


class MainWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("TFG - Visor por Consulta SQL")
        self.resize(1700, 1000)

        # =========================
        # LAYOUT PRINCIPAL
        # =========================
        self.main_layout = QHBoxLayout(self)
        self.main_layout.setContentsMargins(8, 8, 8, 8)
        self.main_layout.setSpacing(10)

        # =========================
        # PANEL IZQUIERDO (MEJORADO)
        # =========================
        self.left_panel = QVBoxLayout()
        self.left_panel.setSpacing(12)

        # ---------- SQL ----------
        grupo_sql = QGroupBox("Consulta SQL")
        layout_sql = QVBoxLayout()

        self.sql_input = QTextEdit()
        self.sql_input.setPlaceholderText("SELECT ST_AsEWKT(geom) FROM tabla...")

        self.btn_ejecutar = QPushButton("Ejecutar consulta")

        layout_sql.addWidget(self.sql_input)
        layout_sql.addWidget(self.btn_ejecutar)
        grupo_sql.setLayout(layout_sql)

        # ---------- CAPAS ----------
        grupo_capas = QGroupBox("Capas")
        layout_capas = QVBoxLayout()

        self.lista_capas = QListWidget()
        self.btn_borrar = QPushButton("Borrar capa")

        layout_capas.addWidget(self.lista_capas)
        layout_capas.addWidget(self.btn_borrar)
        grupo_capas.setLayout(layout_capas)

        # ---------- VISUAL ----------
        grupo_visual = QGroupBox("Visualización")
        layout_visual = QVBoxLayout()

        self.btn_color = QPushButton("Cambiar color")

        self.slider_opacidad = QSlider(Qt.Horizontal)
        self.slider_opacidad.setRange(0, 100)
        self.slider_opacidad.setValue(100)

        layout_visual.addWidget(self.btn_color)
        layout_visual.addWidget(QLabel("Opacidad"))
        layout_visual.addWidget(self.slider_opacidad)
        grupo_visual.setLayout(layout_visual)

        # ---------- FILTROS ----------
        grupo_filtros = QGroupBox("Filtros de rayos")
        layout_filtros = QVBoxLayout()

        self.chk_directo = QCheckBox("Rayos directos")
        self.chk_reflejado = QCheckBox("Rayos reflejados")
        self.chk_difractado = QCheckBox("Rayos difractados")

        self.chk_directo.setChecked(True)
        self.chk_reflejado.setChecked(True)
        self.chk_difractado.setChecked(True)

        layout_filtros.addWidget(self.chk_directo)
        layout_filtros.addWidget(self.chk_reflejado)
        layout_filtros.addWidget(self.chk_difractado)
        grupo_filtros.setLayout(layout_filtros)

        # ---------- INFO ----------
        grupo_info = QGroupBox("Información del objeto")
        layout_info = QVBoxLayout()

        self.info_text = QTextEdit()
        self.info_text.setReadOnly(True)
        self.info_text.setMaximumHeight(150)

        layout_info.addWidget(self.info_text)
        grupo_info.setLayout(layout_info)

        # Añadir todo al panel izquierdo
        for g in [
            grupo_sql,
            grupo_capas,
            grupo_visual,
            grupo_filtros,
            grupo_info
        ]:
            self.left_panel.addWidget(g)

        self.main_layout.addLayout(self.left_panel, 1)

        # =========================
        # PANEL DERECHO (SIN TOCAR)
        # =========================
        self.plotter = QtInteractor(self)
        self.main_layout.addWidget(self.plotter, 3)
        self.plotter.add_axes()

        # =========================
        # CONEXIÓN BD
        # =========================
        try:
            self.conn = conectar_bd()
        except Exception as e:
            QMessageBox.critical(self, "Error BD", str(e))
            sys.exit(1)

        # =========================
        # VISOR 3D (SIN TOCAR)
        # =========================
        self.visor = Visor3D(self.plotter)
        self.visor.set_info_callback(self.mostrar_info)

        # =========================
        # SEÑALES (IGUAL)
        # =========================
        self.btn_ejecutar.clicked.connect(self.on_ejecutar)
        self.btn_borrar.clicked.connect(self.on_borrar_capa)

        self.lista_capas.itemDoubleClicked.connect(self.on_toggle_capa)
        self.slider_opacidad.valueChanged.connect(self.on_opacidad)
        self.btn_color.clicked.connect(self.on_color)

        self.chk_directo.stateChanged.connect(self.on_filtrar_rayos)
        self.chk_reflejado.stateChanged.connect(self.on_filtrar_rayos)
        self.chk_difractado.stateChanged.connect(self.on_filtrar_rayos)

    # =========================
    # LOGICA (SIN CAMBIOS)
    # =========================
    def on_ejecutar(self):
        sql = self.sql_input.toPlainText()
        try:
            capas_antes = len(self.visor.capas)
            self.visor.ejecutar_consulta(sql, self.conn)

            for i in range(capas_antes, len(self.visor.capas)):
                self.lista_capas.addItem(f"Capa {i + 1}")

        except Exception as e:
            QMessageBox.critical(self, "Error", str(e))

    def on_toggle_capa(self):
        index = self.lista_capas.currentRow()
        self.visor.toggle_capa(index)

    def on_opacidad(self, valor):
        index = self.lista_capas.currentRow()
        self.visor.cambiar_opacidad(index, valor)

    def on_color(self):
        index = self.lista_capas.currentRow()
        if index < 0:
            return

        color = QColorDialog.getColor()
        if color.isValid():
            self.visor.cambiar_color(index, color)

    def on_borrar_capa(self):
        index = self.lista_capas.currentRow()
        if index < 0:
            QMessageBox.warning(self, "Aviso", "Selecciona una capa")
            return

        self.visor.borrar_capa(index)
        self.lista_capas.takeItem(index)

    def on_filtrar_rayos(self):
        self.visor.filtrar_rayos(
            self.chk_directo.isChecked(),
            self.chk_reflejado.isChecked(),
            self.chk_difractado.isChecked()
        )

    def mostrar_info(self, texto):
        self.info_text.setText(texto)

    def closeEvent(self, event):
        cerrar_bd(self.conn)
        event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)

    # Estilo ligero (no rompe nada)
    app.setStyle("Fusion")

    win = MainWindow()
    win.show()
    sys.exit(app.exec())