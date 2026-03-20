import sys
from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QLabel,
    QPushButton, QMessageBox, QHBoxLayout, QTextEdit,
    QListWidget, QSlider, QCheckBox, QColorDialog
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

        # -------------------------
        # Layout principal
        # -------------------------
        self.main_layout = QHBoxLayout(self)

        # -------------------------
        # Panel izquierdo
        # -------------------------
        self.left_panel = QVBoxLayout()

        self.label = QLabel("Escribe tu consulta SQL (ST_AsEWKT):")
        self.sql_input = QTextEdit()

        self.btn_ejecutar = QPushButton("Ejecutar consulta")
        self.btn_grid = QPushButton("Mostrar / ocultar referencia")
        self.btn_borrar = QPushButton("Borrar capa")

        self.lista_capas = QListWidget()

        self.btn_color = QPushButton("Cambiar color")
        self.slider_opacidad = QSlider(Qt.Horizontal)
        self.slider_opacidad.setRange(0, 100)
        self.slider_opacidad.setValue(100)

        self.chk_directo = QCheckBox("Rayos directos")
        self.chk_reflejado = QCheckBox("Rayos reflejados")
        self.chk_difractado = QCheckBox("Rayos difractados")

        self.info_label = QLabel("Información del objeto:")
        self.info_text = QTextEdit()
        self.info_text.setReadOnly(True)
        self.info_text.setMaximumHeight(150)

        self.chk_directo.setChecked(True)
        self.chk_reflejado.setChecked(True)
        self.chk_difractado.setChecked(True)

        

        for w in [
            self.label, self.sql_input, self.btn_ejecutar,
            self.lista_capas, self.btn_color, self.slider_opacidad,
            self.chk_directo, self.chk_reflejado, self.chk_difractado,
            self.info_label, self.info_text
        ]:
            self.left_panel.addWidget(w)

        self.main_layout.addLayout(self.left_panel, 1)

        # -------------------------
        # Panel derecho (PyVista)
        # -------------------------
        self.plotter = QtInteractor(self)
        self.main_layout.addWidget(self.plotter, 3)
        self.plotter.add_axes()

        # -------------------------
        # Conexión BD
        # -------------------------
        try:
            self.conn = conectar_bd()
        except Exception as e:
            QMessageBox.critical(self, "Error BD", str(e))
            sys.exit(1)

        # -------------------------
        # Visor 3D
        # -------------------------
        self.visor = Visor3D(self.plotter)
        self.visor.set_info_callback(self.mostrar_info)
        # -------------------------
        # Señales
        # -------------------------
        self.btn_ejecutar.clicked.connect(self.on_ejecutar)
        self.btn_grid.clicked.connect(self.visor.toggle_grid)
        self.btn_borrar.clicked.connect(self.on_borrar_capa)

        self.lista_capas.itemDoubleClicked.connect(self.on_toggle_capa)
        self.slider_opacidad.valueChanged.connect(self.on_opacidad)
        self.btn_color.clicked.connect(self.on_color)

        self.chk_directo.stateChanged.connect(self.on_filtrar_rayos)
        self.chk_reflejado.stateChanged.connect(self.on_filtrar_rayos)
        self.chk_difractado.stateChanged.connect(self.on_filtrar_rayos)

        

    # -------------------------
    # Slots
    # -------------------------
    def on_ejecutar(self):
        sql = self.sql_input.toPlainText()
        try:
            capas_antes = len(self.visor.capas)
            self.visor.ejecutar_consulta(sql, self.conn)

            # Añadir capas nuevas a la lista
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

    

    # -------------------------
    # Cierre
    # -------------------------
    def closeEvent(self, event):
        cerrar_bd(self.conn)
        event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    win = MainWindow()
    win.show()
    sys.exit(app.exec())