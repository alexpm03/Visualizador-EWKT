import sys
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout,
    QPushButton, QHBoxLayout, QTextEdit,
    QListWidget, QSlider, QCheckBox, QColorDialog,
    QGroupBox, QToolBar, QWidgetAction, QMenu, QFrame,
    QListWidgetItem, QMessageBox, QLabel, QDoubleSpinBox, QToolButton, QInputDialog
)
from PySide6.QtCore import Qt, QObject, QThread, Signal
from PySide6.QtGui import QIcon, QCursor, QAction
from pyvistaqt import QtInteractor

from core.conexionBD import conectar_bd, cerrar_bd
from core.historial_sql import HistorialConsultas
from visualizacion.visor3D import Visor3D
from interfaz.funciones_ui import FuncionesUI


class LayerItemWidget(QWidget):
    def __init__(self, main_window, title, visible=True):
        super().__init__()
        self.main_window = main_window

        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 2, 4, 2)

        self.btn_visible = QToolButton()
        self.btn_visible.clicked.connect(self._on_toggle_visibility)

        self.btn_label = QPushButton(title)
        self.btn_label.setFlat(True)
        self.btn_label.setStyleSheet("text-align: left; padding: 2px 6px;")
        self.btn_label.clicked.connect(self._on_select)

        self.btn_menu = QToolButton()
        self.btn_menu.setText("⋯")
        self.btn_menu.clicked.connect(self._on_open_menu)

        layout.addWidget(self.btn_visible)
        layout.addWidget(self.btn_label, 1)
        layout.addWidget(self.btn_menu)

        self.set_visible(visible)

    def _row(self):
        return self.main_window.row_for_layer_widget(self)

    def _on_select(self):
        row = self._row()
        if row >= 0:
            self.main_window.lista_capas.setCurrentRow(row)

    def _on_toggle_visibility(self):
        row = self._row()
        if row >= 0:
            self.main_window.toggle_capa_por_indice(row)

    def _on_open_menu(self):
        row = self._row()
        if row < 0:
            return

        self.main_window.lista_capas.setCurrentRow(row)

        menu = QMenu(self)
        visible = self.main_window.capa_visible(row)
        action_toggle = menu.addAction("Ocultar capa" if visible else "Mostrar capa")
        action_rename = menu.addAction("Renombrar capa")
        action_delete = menu.addAction("Borrar capa")

        accion = menu.exec(self.btn_menu.mapToGlobal(self.btn_menu.rect().bottomLeft()))
        if accion == action_toggle:
            self.main_window.toggle_capa_por_indice(row)
        elif accion == action_rename:
            self.main_window.renombrar_capa_por_indice(row)
        elif accion == action_delete:
            self.main_window.borrar_capa_por_indice(row)

    def set_title(self, title):
        self.btn_label.setText(title)

    def set_visible(self, visible):
        icono = self.main_window.icon_visible if visible else self.main_window.icon_oculto
        self.btn_visible.setIcon(icono)
        self.btn_visible.setToolTip("Ocultar capa" if visible else "Mostrar capa")


class QueryWorker(QObject):
    finished = Signal(dict)
    failed = Signal(str)

    def __init__(self, visor, conn, sql, height):
        super().__init__()
        self.visor = visor
        self.conn = conn
        self.sql = sql
        self.height = height

    def run(self):
        try:
            resultados, sql_elapsed, summary = self.visor.ejecutar_sql(self.sql, self.conn)
            if resultados is None:
                self.finished.emit(summary)
                return

            prepared, stats, parse_times = self.visor.preparar_datos_consulta(
                resultados,
                height=self.height
            )
            self.finished.emit({
                "summary": summary,
                "prepared": prepared,
                "stats": stats,
                "sql": self.sql,
                "sql_elapsed": sql_elapsed,
                "parse_times": parse_times,
            })
        except Exception as exc:
            self.failed.emit(str(exc))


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

        self.menu_navegacion.addAction(self.action_reset_camera)
        self.menu_navegacion.addSeparator()
        self.menu_navegacion.addAction(self.action_vista_superior)
        self.menu_navegacion.addAction(self.action_vista_frontal)
        self.menu_navegacion.addAction(self.action_vista_lateral)
        self.menu_navegacion.addSeparator()
        self.menu_navegacion.addAction(self.action_zoom_capa)

        self.btn_navegacion.setMenu(self.menu_navegacion)

        self.btn_medidas = QPushButton("Medidas ▼")
        self.toolbar.addWidget(self.btn_medidas)

        self.menu_medidas = QMenu()
        self.action_grid_scene = QAction("Rejilla escena completa", self)
        self.action_grid_capa = QAction("Rejilla capa seleccionada", self)
        self.action_hide_grid = QAction("Ocultar rejilla", self)

        self.menu_medidas.addAction(self.action_grid_scene)
        self.menu_medidas.addAction(self.action_grid_capa)
        self.menu_medidas.addAction(self.action_hide_grid)

        self.btn_medidas.setMenu(self.menu_medidas)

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
        layout_capas.addWidget(self.lista_capas)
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
        self.query_thread = None
        self.query_worker = None
        self.query_en_curso = False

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
        self.btn_borrar_historial.clicked.connect(self.on_borrar_consulta_historial)
        self.btn_limpiar_historial.clicked.connect(self.on_limpiar_historial)
        self.action_borrar_capa_toolbar.triggered.connect(self.on_borrar_capa_seleccionada)
        self.action_renombrar_capa.triggered.connect(self.on_renombrar_capa_seleccionada)
        self.action_borrar_todas.triggered.connect(self.on_borrar_todas_capas)
        self.action_ocultar_todas.triggered.connect(lambda: self.set_visibilidad_todas_capas(False))
        self.action_mostrar_todas.triggered.connect(lambda: self.set_visibilidad_todas_capas(True))
        self.action_reset_camera.triggered.connect(self.visor.reset_camera)
        self.action_vista_superior.triggered.connect(self.visor.vista_superior)
        self.action_vista_frontal.triggered.connect(self.visor.vista_frontal)
        self.action_vista_lateral.triggered.connect(self.visor.vista_lateral)
        self.action_zoom_capa.triggered.connect(self.on_zoom_capa_seleccionada)
        self.action_grid_scene.triggered.connect(self.on_grid_scene)
        self.action_grid_capa.triggered.connect(self.on_grid_capa_seleccionada)
        self.action_hide_grid.triggered.connect(self.visor.hide_grid)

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
    def on_filtrar(self):
        self.funciones.filtrar_rayos(
            self.chk_directo.isChecked(),
            self.chk_reflejado.isChecked(),
            self.chk_difractado.isChecked()
        )

    def on_ejecutar(self):
        if self.query_en_curso:
            QMessageBox.information(self, "Consulta en curso", "Espera a que termine la consulta actual.")
            return

        sql = self.sql_input.toPlainText()
        if not sql.strip():
            QMessageBox.warning(self, "Aviso", "La consulta SQL está vacía")
            return

        longitud_conos = self.spin_longitud_conos.value()
        self.query_en_curso = True
        self.set_ui_running_state(True)
        self.info_text.setText("Ejecutando consulta y preparando geometrías...")

        self.query_thread = QThread(self)
        self.query_worker = QueryWorker(self.visor, self.conn, sql, longitud_conos)
        self.query_worker.moveToThread(self.query_thread)

        self.query_thread.started.connect(self.query_worker.run)
        self.query_worker.finished.connect(self.on_query_worker_finished)
        self.query_worker.failed.connect(self.on_query_worker_failed)
        self.query_worker.finished.connect(self.query_thread.quit)
        self.query_worker.failed.connect(self.query_thread.quit)
        self.query_worker.finished.connect(self.query_worker.deleteLater)
        self.query_worker.failed.connect(self.query_worker.deleteLater)
        self.query_thread.finished.connect(self.query_thread.deleteLater)

        self.query_thread.start()

    def on_query_worker_finished(self, payload):
        self.query_en_curso = False
        self.set_ui_running_state(False)

        if "summary" not in payload:
            resultado = payload
            mensaje_error = resultado.get("error") or "No se pudo ejecutar la consulta."
            self.info_text.setText(f"Error SQL:\n{mensaje_error}")
            QMessageBox.critical(self, "Error en la consulta", mensaje_error)
            return

        capas_antes = len(self.visor.capas)
        resultado = self.visor.aplicar_datos_preparados(
            payload["prepared"],
            payload["sql"],
            payload["stats"],
            sql_elapsed=payload["sql_elapsed"]
        )

        self.historial.agregar(payload["sql"])
        self.actualizar_lista_historial()

        for i in range(capas_antes, len(self.visor.capas)):
            self.agregar_item_capa(self.visor.capas[i], i + 1)

        self.mostrar_resumen_consulta(resultado)
        self.query_thread = None
        self.query_worker = None

    def on_query_worker_failed(self, mensaje):
        self.query_en_curso = False
        self.set_ui_running_state(False)
        self.info_text.setText(f"Error interno:\n{mensaje}")
        QMessageBox.critical(self, "Error interno", mensaje)
        self.query_thread = None
        self.query_worker = None

    def set_ui_running_state(self, running):
        self.btn_ejecutar.setEnabled(not running)
        self.sql_input.setReadOnly(running)
        self.btn_capas_toolbar.setEnabled(not running)
        self.btn_visualizacion.setEnabled(not running)
        self.btn_conos_keller.setEnabled(not running)
        self.btn_navegacion.setEnabled(not running)
        self.btn_medidas.setEnabled(not running)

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
            self.refrescar_titulos_capas()

    def on_borrar_capa_seleccionada(self):
        index = self.lista_capas.currentRow()
        if index < 0:
            QMessageBox.warning(self, "Aviso", "Selecciona una capa primero")
            return
        self.borrar_capa_por_indice(index)

    def on_renombrar_capa_seleccionada(self):
        index = self.lista_capas.currentRow()
        if index < 0:
            QMessageBox.warning(self, "Aviso", "Selecciona una capa primero")
            return
        self.renombrar_capa_por_indice(index)

    def on_zoom_capa_seleccionada(self):
        index = self.funciones.capa_seleccionada()
        if index is None:
            return

        if not self.visor.zoom_capa(index):
            QMessageBox.information(self, "Navegación 3D", "No se pudo calcular el zoom para la capa seleccionada.")

    def on_grid_scene(self):
        self.visor.show_grid_scene()

    def on_grid_capa_seleccionada(self):
        index = self.lista_capas.currentRow()
        if index < 0:
            QMessageBox.warning(self, "Aviso", "Selecciona una capa primero")
            return

        if not self.visor.show_grid_capa(index):
            QMessageBox.information(self, "Navegación 3D", "No se pudo mostrar la rejilla para la capa seleccionada.")

    def row_for_layer_widget(self, widget):
        for index in range(self.lista_capas.count()):
            item = self.lista_capas.item(index)
            if self.lista_capas.itemWidget(item) is widget:
                return index
        return -1

    def capa_visible(self, index):
        if index < 0 or index >= self.lista_capas.count():
            return False
        item = self.lista_capas.item(index)
        return bool(item.data(Qt.UserRole))

    def agregar_item_capa(self, capa, numero):
        item = QListWidgetItem()
        item.setData(Qt.UserRole, True)
        item.setToolTip(self.formatear_tooltip_capa(capa))
        widget = LayerItemWidget(self, self.formatear_nombre_capa(capa, numero), visible=True)
        item.setSizeHint(widget.sizeHint())
        self.lista_capas.addItem(item)
        self.lista_capas.setItemWidget(item, widget)

    def refrescar_titulos_capas(self):
        for index, capa in enumerate(self.visor.capas):
            item = self.lista_capas.item(index)
            if item is None:
                continue
            widget = self.lista_capas.itemWidget(item)
            if widget is not None:
                widget.set_title(self.formatear_nombre_capa(capa, index + 1))
                widget.set_visible(capa.visible)
            item.setToolTip(self.formatear_tooltip_capa(capa))

    def toggle_capa_por_indice(self, index):
        if index < 0 or index >= len(self.visor.capas):
            return

        self.visor.toggle_capa(index)
        item = self.lista_capas.item(index)
        widget = self.lista_capas.itemWidget(item)
        visible = self.visor.capas[index].visible
        if item is not None:
            item.setData(Qt.UserRole, visible)
        if widget is not None:
            widget.set_visible(visible)

    def renombrar_capa_por_indice(self, index):
        if index < 0 or index >= self.lista_capas.count():
            return

        item = self.lista_capas.item(index)
        widget = self.lista_capas.itemWidget(item)
        nombre_actual = widget.btn_label.text() if widget is not None else self.formatear_nombre_capa(self.visor.capas[index], index + 1)
        nuevo_nombre, ok = QInputDialog.getText(
            self,
            "Renombrar capa",
            "Nuevo nombre de la capa:",
            text=nombre_actual
        )

        if ok and nuevo_nombre.strip():
            if widget is not None:
                widget.set_title(nuevo_nombre.strip())

    def borrar_capa_por_indice(self, index):
        if index < 0 or index >= len(self.visor.capas):
            return

        self.funciones.borrar_capa(index)
        self.refrescar_titulos_capas()

    def set_visibilidad_todas_capas(self, visible):
        self.funciones.set_visibilidad_todas(visible)

        for index in range(self.lista_capas.count()):
            item = self.lista_capas.item(index)
            widget = self.lista_capas.itemWidget(item)
            if item is not None:
                item.setData(Qt.UserRole, visible)
            if widget is not None:
                widget.set_visible(visible)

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
