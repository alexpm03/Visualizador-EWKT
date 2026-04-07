import sys
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout,
    QPushButton, QHBoxLayout, QTextEdit,
    QListWidget, QSlider, QCheckBox, QColorDialog,
    QGroupBox, QToolBar, QWidgetAction, QMenu, QFrame,
    QListWidgetItem, QMessageBox, QLabel, QDoubleSpinBox
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QCursor, QAction
from pyvistaqt import QtInteractor

from core.conexionBD import conectar_bd, cerrar_bd
from core.historial_sql import HistorialConsultas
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

        self.btn_conos_keller = QPushButton("Conos Keller ▼")
        self.toolbar.addWidget(self.btn_conos_keller)

        self.menu_conos_keller = QMenu()

        self.spin_longitud_conos = QDoubleSpinBox()
        self.spin_longitud_conos.setRange(0.1, 1000.0)
        self.spin_longitud_conos.setDecimals(2)
        self.spin_longitud_conos.setSingleStep(1.0)
        self.spin_longitud_conos.setValue(10.0)

        self.lbl_longitud_conos = QLabel("Longitud")

        action_label_conos = QWidgetAction(self)
        action_label_conos.setDefaultWidget(self.lbl_longitud_conos)
        self.menu_conos_keller.addAction(action_label_conos)

        action_spin_conos = QWidgetAction(self)
        action_spin_conos.setDefaultWidget(self.spin_longitud_conos)
        self.menu_conos_keller.addAction(action_spin_conos)

        self.btn_conos_keller.setMenu(self.menu_conos_keller)

        self.btn_capas_toolbar = QPushButton("Capas ▼")
        self.toolbar.addWidget(self.btn_capas_toolbar)

        self.menu_capas = QMenu()
        self.action_borrar_capa_toolbar = QAction("Borrar capa seleccionada", self)
        self.action_renombrar_capa = QAction("Renombrar capa seleccionada", self)
        self.action_borrar_todas = QAction("Borrar todas las capas", self)
        self.action_ocultar_todas = QAction("Ocultar todas las capas", self)
        self.action_mostrar_todas = QAction("Mostrar todas las capas", self)

        self.menu_capas.addAction(self.action_borrar_capa_toolbar)
        self.menu_capas.addAction(self.action_renombrar_capa)
        self.menu_capas.addSeparator()
        self.menu_capas.addAction(self.action_ocultar_todas)
        self.menu_capas.addAction(self.action_mostrar_todas)
        self.menu_capas.addAction(self.action_borrar_todas)

        self.btn_capas_toolbar.setMenu(self.menu_capas)

        self.btn_navegacion = QPushButton("Navegación 3D ▼")
        self.toolbar.addWidget(self.btn_navegacion)

        self.menu_navegacion = QMenu()
        self.action_reset_camera = QAction("Reset cámara", self)
        self.action_vista_superior = QAction("Vista superior", self)
        self.action_vista_frontal = QAction("Vista frontal", self)
        self.action_vista_lateral = QAction("Vista lateral", self)
        self.action_zoom_capa = QAction("Zoom a capa seleccionada", self)
        self.action_grid_scene = QAction("Rejilla escena completa", self)
        self.action_grid_capa = QAction("Rejilla capa seleccionada", self)
        self.action_hide_grid = QAction("Ocultar rejilla", self)

        self.menu_navegacion.addAction(self.action_reset_camera)
        self.menu_navegacion.addSeparator()
        self.menu_navegacion.addAction(self.action_vista_superior)
        self.menu_navegacion.addAction(self.action_vista_frontal)
        self.menu_navegacion.addAction(self.action_vista_lateral)
        self.menu_navegacion.addSeparator()
        self.menu_navegacion.addAction(self.action_zoom_capa)
        self.menu_navegacion.addSeparator()
        self.menu_navegacion.addAction(self.action_grid_scene)
        self.menu_navegacion.addAction(self.action_grid_capa)
        self.menu_navegacion.addAction(self.action_hide_grid)

        self.btn_navegacion.setMenu(self.menu_navegacion)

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

        grupo_historial = QGroupBox("Historial SQL")
        layout_historial = QVBoxLayout()

        self.lista_historial = QListWidget()
        self.btn_borrar_historial = QPushButton("Borrar consulta seleccionada")
        self.btn_limpiar_historial = QPushButton("Limpiar historial")

        layout_historial.addWidget(self.lista_historial)
        layout_historial.addWidget(self.btn_borrar_historial)
        layout_historial.addWidget(self.btn_limpiar_historial)
        grupo_historial.setLayout(layout_historial)

        self.left_panel.addWidget(grupo_sql)
        self.left_panel.addWidget(grupo_capas)
        self.left_panel.addWidget(grupo_historial)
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
        self.visor = Visor3D(self.plotter, {"performance_debug": True})
        self.historial = HistorialConsultas()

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
        self.btn_borrar_historial.clicked.connect(self.on_borrar_consulta_historial)
        self.btn_limpiar_historial.clicked.connect(self.on_limpiar_historial)
        self.action_borrar_capa_toolbar.triggered.connect(
            lambda: self.funciones.borrar_capa(self.funciones.capa_seleccionada())
        )
        self.action_renombrar_capa.triggered.connect(
            lambda: self.funciones.renombrar_capa(self.funciones.capa_seleccionada())
        )
        self.action_borrar_todas.triggered.connect(self.on_borrar_todas_capas)
        self.action_ocultar_todas.triggered.connect(lambda: self.funciones.set_visibilidad_todas(False))
        self.action_mostrar_todas.triggered.connect(lambda: self.funciones.set_visibilidad_todas(True))
        self.action_reset_camera.triggered.connect(self.visor.reset_camera)
        self.action_vista_superior.triggered.connect(self.visor.vista_superior)
        self.action_vista_frontal.triggered.connect(self.visor.vista_frontal)
        self.action_vista_lateral.triggered.connect(self.visor.vista_lateral)
        self.action_zoom_capa.triggered.connect(self.on_zoom_capa_seleccionada)
        self.action_grid_scene.triggered.connect(self.on_grid_scene)
        self.action_grid_capa.triggered.connect(self.on_grid_capa_seleccionada)
        self.action_hide_grid.triggered.connect(self.visor.hide_grid)

        self.lista_capas.itemClicked.connect(self.on_toggle_capa_click)
        self.lista_capas.itemSelectionChanged.connect(self.on_seleccionar_capa)
        self.lista_historial.itemClicked.connect(self.on_cargar_consulta_historial)
        self.lista_historial.itemDoubleClicked.connect(self.on_reejecutar_consulta_historial)

        self.slider_opacidad.valueChanged.connect(lambda v: self.funciones.cambiar_opacidad(v))
        self.btn_color.clicked.connect(lambda: self.funciones.cambiar_color(QColorDialog.getColor()))

        self.chk_directo.stateChanged.connect(self.on_filtrar)
        self.chk_reflejado.stateChanged.connect(self.on_filtrar)
        self.chk_difractado.stateChanged.connect(self.on_filtrar)

        self.slider_cam_x.valueChanged.connect(lambda v: self.funciones.actualizar_cam_x(self.plotter, v))
        self.slider_cam_z.valueChanged.connect(lambda v: self.funciones.actualizar_cam_z(self.plotter, v))

        self.actualizar_lista_historial()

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
        if not sql.strip():
            QMessageBox.warning(self, "Aviso", "La consulta SQL está vacía")
            return

        capas_antes = len(self.visor.capas)
        longitud_conos = self.spin_longitud_conos.value()

        resultado = self.visor.ejecutar_consulta(sql, self.conn, height=longitud_conos)

        if not resultado.get("success"):
            mensaje_error = resultado.get("error") or "No se pudo ejecutar la consulta."
            self.info_text.setText(f"Error SQL:\n{mensaje_error}")
            QMessageBox.critical(self, "Error en la consulta", mensaje_error)
            return

        self.historial.agregar(sql)
        self.actualizar_lista_historial()

        for i in range(capas_antes, len(self.visor.capas)):
            capa = self.visor.capas[i]
            self.funciones.agregar_capa(
                self.formatear_nombre_capa(capa, i + 1),
                self.formatear_tooltip_capa(capa)
            )

        self.mostrar_resumen_consulta(resultado)

    def mostrar_resumen_consulta(self, resultado):
        stats = resultado.get("stats", {})
        filas = resultado.get("rows", 0)
        capas = resultado.get("added_layers", 0)

        if filas == 0:
            self.info_text.setText("La consulta se ejecutó correctamente, pero no devolvió filas.")
            QMessageBox.information(self, "Consulta ejecutada", "La consulta no devolvió resultados.")
            return

        lineas = [
            "Consulta ejecutada correctamente.",
            f"Filas devueltas: {filas}",
            f"Capas añadidas: {capas}",
        ]

        if stats:
            lineas.extend([
                f"Polígonos: {stats.get('polygons', 0)}",
                f"Líneas: {stats.get('linestrings', 0)}",
                f"Puntos: {stats.get('points', 0)}",
                f"Conos: {stats.get('conos', 0)}",
            ])

        self.info_text.setText("\n".join(lineas))

    def formatear_nombre_capa(self, capa, numero):
        metadata = capa.metadata or {}
        tipo = metadata.get("Tipo", capa.tipo)

        if capa.tipo == "POLYGON":
            return f"Capa {numero} | POLYGON | {metadata.get('Elementos', 0)} elementos"

        if capa.tipo == "LINESTRING":
            return f"Capa {numero} | LINESTRING | {metadata.get('Total', 0)} rayos"

        if capa.tipo == "POINT":
            return f"Capa {numero} | POINT | {metadata.get('Elementos', 0)} elementos"

        if capa.tipo == "CONE":
            return f"Capa {numero} | CONE | {metadata.get('Cantidad', 0)} conos"

        return f"Capa {numero} | {tipo}"

    def formatear_tooltip_capa(self, capa):
        metadata = capa.metadata or {}
        lineas = [f"Tipo: {metadata.get('Tipo', capa.tipo)}"]

        if capa.tipo == "POLYGON":
            lineas.append(f"Elementos: {metadata.get('Elementos', 0)}")
            lineas.append(f"Vértices: {metadata.get('n de vértices', 0)}")
        elif capa.tipo == "LINESTRING":
            lineas.append(f"Total: {metadata.get('Total', 0)}")
            lineas.append(f"Directos: {metadata.get('Directos', 0)}")
            lineas.append(f"Reflejados: {metadata.get('Reflejados', 0)}")
            lineas.append(f"Difractados: {metadata.get('Difractados', 0)}")
        elif capa.tipo == "POINT":
            lineas.append(f"Elementos: {metadata.get('Elementos', 0)}")
            lineas.append(f"Vértices: {metadata.get('n de vértices', 0)}")
        elif capa.tipo == "CONE":
            lineas.append(f"Conos: {metadata.get('Cantidad', 0)}")
            lineas.append(f"Altura: {metadata.get('Altura', 0)}")

        lineas.append("")
        lineas.append("Click en el icono para mostrar/ocultar")
        return "\n".join(lineas)

    def on_seleccionar_capa(self):
        index = self.lista_capas.currentRow()
        if index < 0 or index >= len(self.visor.capas):
            return

        capa = self.visor.capas[index]
        metadata = capa.metadata or {}

        lineas = [
            f"Capa seleccionada: {index + 1}",
            f"Tipo: {metadata.get('Tipo', capa.tipo)}",
        ]

        for clave, valor in metadata.items():
            if clave == "Tipo":
                continue
            lineas.append(f"{clave}: {valor}")

        if capa.sql:
            lineas.extend(["", "SQL de origen:", capa.sql])

        self.info_text.setText("\n".join(lineas))

    def actualizar_lista_historial(self):
        self.lista_historial.clear()

        for entrada in self.historial.listar():
            preview = " ".join(entrada["sql"].split())
            if len(preview) > 80:
                preview = preview[:77] + "..."

            etiqueta = f"{entrada['timestamp']} | {preview}"
            item = QListWidgetItem(etiqueta)
            item.setData(Qt.UserRole, entrada["sql"])
            item.setToolTip(entrada["sql"])
            self.lista_historial.addItem(item)

    def on_cargar_consulta_historial(self, item):
        sql = item.data(Qt.UserRole)
        if sql:
            self.sql_input.setPlainText(sql)

    def on_reejecutar_consulta_historial(self, item):
        self.on_cargar_consulta_historial(item)
        self.on_ejecutar()

    def on_borrar_consulta_historial(self):
        index = self.lista_historial.currentRow()
        if index < 0:
            QMessageBox.warning(self, "Aviso", "Selecciona una consulta del historial")
            return

        self.historial.borrar(index)
        self.actualizar_lista_historial()

    def on_limpiar_historial(self):
        respuesta = QMessageBox.question(
            self,
            "Limpiar historial",
            "¿Quieres borrar todo el historial de consultas?"
        )
        if respuesta == QMessageBox.Yes:
            self.historial.limpiar()
            self.actualizar_lista_historial()

    def on_borrar_todas_capas(self):
        if not self.visor.capas:
            QMessageBox.information(self, "Capas", "No hay capas para borrar.")
            return

        respuesta = QMessageBox.question(
            self,
            "Borrar todas las capas",
            "¿Quieres borrar todas las capas cargadas?"
        )
        if respuesta == QMessageBox.Yes:
            self.funciones.borrar_todas_capas()
            self.info_text.clear()

    def on_zoom_capa_seleccionada(self):
        index = self.funciones.capa_seleccionada()
        if index is None:
            return

        if not self.visor.zoom_capa(index):
            QMessageBox.information(self, "Navegación 3D", "No se pudo calcular el zoom para la capa seleccionada.")

    def on_grid_scene(self):
        self.visor.show_grid_scene()

    def on_grid_capa_seleccionada(self):
        index = self.funciones.capa_seleccionada()
        if index is None:
            return

        if not self.visor.show_grid_capa(index):
            QMessageBox.information(self, "Navegación 3D", "No se pudo mostrar la rejilla para la capa seleccionada.")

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
