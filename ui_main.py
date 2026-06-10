import sys
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout,
    QPushButton, QHBoxLayout, QTextEdit,
    QListWidget, QSlider, QCheckBox, QColorDialog,
    QGroupBox, QToolBar, QWidgetAction, QMenu, QFrame,
    QListWidgetItem, QMessageBox, QLabel, QDoubleSpinBox, QToolButton, QInputDialog,
    QDockWidget, QPlainTextEdit, QTableWidget, QTableWidgetItem, QAbstractItemView, QHeaderView,
    QFileDialog,
    QSplitter,
    QStyle,
    QSizePolicy
)
from PySide6.QtCore import Qt, QObject, QThread, Signal, QSize
from PySide6.QtGui import QIcon, QCursor, QAction
from pyvistaqt import QtInteractor
import csv
import numpy as np
import time
from core.conexionBD import (
    conectar_bd,
    cerrar_bd,
    conectar_bd_config,
    guardar_db_config,
    get_db_perfil_activo,
    cargar_db_config,
)
from core.historial_sql import HistorialConsultas
from visualizacion.visor3D import Visor3D
from interfaz.funciones_ui import FuncionesUI
from interfaz.ventanaBDD import configVentanaBD, esquemaBDD
# (ángulos) ahora se muestran en un dock lateral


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
        self.action_inspeccion = QAction("Modo inspección", self)
        self.action_inspeccion.setCheckable(True)
        self.action_modo_angulo = QAction("Modo ángulo (3 clicks)", self)
        self.action_modo_angulo.setCheckable(True)
        self.action_limpiar_mediciones = QAction("Limpiar mediciones", self)
        self.action_export_mediciones = QAction("Exportar mediciones (CSV)", self)
        self.action_export_capa = QAction("Exportar capa seleccionada (CSV)", self)

        self.menu_medidas.addAction(self.action_grid_scene)
        self.menu_medidas.addAction(self.action_grid_capa)
        self.menu_medidas.addAction(self.action_hide_grid)
        self.menu_medidas.addSeparator()
        self.menu_medidas.addAction(self.action_inspeccion)
        self.menu_medidas.addAction(self.action_modo_angulo)
        self.menu_medidas.addAction(self.action_limpiar_mediciones)
        self.menu_medidas.addSeparator()
        self.menu_medidas.addAction(self.action_export_mediciones)
        self.menu_medidas.addAction(self.action_export_capa)

        self.btn_medidas.setMenu(self.menu_medidas)

        self.action_toggle_detalles = QAction("Detalles capa", self)
        self.action_toggle_detalles.setCheckable(True)
        self.action_toggle_detalles.setChecked(False)
        self.toolbar.addAction(self.action_toggle_detalles)

        self.action_toggle_detalles_puntos = QAction("Detalles puntos", self)
        self.action_toggle_detalles_puntos.setCheckable(True)
        self.action_toggle_detalles_puntos.setChecked(False)
        self.toolbar.addAction(self.action_toggle_detalles_puntos)

        self.action_toggle_detalles_angulos = QAction("Detalles ángulos", self)
        self.action_toggle_detalles_angulos.setCheckable(True)
        self.action_toggle_detalles_angulos.setChecked(False)
        self.toolbar.addAction(self.action_toggle_detalles_angulos)

        # Estado BD (arriba a la derecha)
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.toolbar.addWidget(spacer)
        self.lbl_db_status = QLabel("")
        self.lbl_db_status.setStyleSheet("padding: 0 8px; color: #444;")
        self.toolbar.addWidget(self.lbl_db_status)

        # =========================
        # SIDEBAR (ICONOS)
        # =========================
        self._setup_sidebar()

        # =========================
        # SPLITTER PRINCIPAL (VISOR + LOG)
        # =========================
        self.main_splitter = QSplitter(Qt.Vertical)
        self.main_layout.addWidget(self.main_splitter)

        # Contenedor superior (panel izquierdo + visor)
        self.top_container = QWidget()
        self.top_layout = QHBoxLayout(self.top_container)
        self.top_layout.setContentsMargins(0, 0, 0, 0)
        self.main_splitter.addWidget(self.top_container)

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
        # Centered sliders so you can move both directions from the default viewpoint.
        self.slider_cam_x.setRange(-500, 500)
        self.slider_cam_z.setRange(-500, 500)
        self.slider_cam_x.setValue(0)
        self.slider_cam_z.setValue(0)

        h_layout.addWidget(self.plotter)
        h_layout.addWidget(self.slider_cam_z)

        frame_layout.addLayout(h_layout)
        frame_layout.addWidget(self.slider_cam_x)

        self.top_layout.addWidget(self.plotter_frame, 3)

        # =========================
        # INFO (LOG INFERIOR)
        # =========================
        self.info_text = QTextEdit()
        self.info_text.setReadOnly(True)
        self.main_splitter.addWidget(self.info_text)
        self.main_splitter.setStretchFactor(0, 4)
        self.main_splitter.setStretchFactor(1, 1)
        self.main_splitter.setSizes([750, 250])

        # =========================
        # DETALLES DE CAPA (DOCK)
        # =========================
        self.dock_detalles = QDockWidget("Detalles de capa", self)
        self.dock_detalles.setAllowedAreas(Qt.LeftDockWidgetArea | Qt.RightDockWidgetArea)
        self.dock_detalles.setFeatures(
            QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetFloatable | QDockWidget.DockWidgetClosable
        )

        detalles_widget = QWidget()
        detalles_layout = QVBoxLayout(detalles_widget)
        detalles_layout.setContentsMargins(8, 8, 8, 8)

        detalles_layout.addWidget(QLabel("Propiedades"))
        self.detalles_table = QTableWidget(0, 2)
        self.detalles_table.setHorizontalHeaderLabels(["Campo", "Valor"])
        self.detalles_table.verticalHeader().setVisible(False)
        self.detalles_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.detalles_table.setSelectionMode(QAbstractItemView.NoSelection)
        self.detalles_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.detalles_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        detalles_layout.addWidget(self.detalles_table, 2)

        detalles_layout.addWidget(QLabel("SQL"))
        self.detalles_sql = QPlainTextEdit()
        self.detalles_sql.setReadOnly(True)
        detalles_layout.addWidget(self.detalles_sql, 1)

        self.dock_detalles.setWidget(detalles_widget)
        self.addDockWidget(Qt.RightDockWidgetArea, self.dock_detalles)
        self.dock_detalles.setMinimumWidth(280)
        self.dock_detalles.hide()
        self.dock_detalles.visibilityChanged.connect(self.on_detalles_visibility_changed)

        # =========================
        # DETALLES DE PUNTOS (DOCK)
        # =========================
        self.dock_detalles_puntos = QDockWidget("Detalles de puntos", self)
        self.dock_detalles_puntos.setAllowedAreas(Qt.LeftDockWidgetArea | Qt.RightDockWidgetArea)
        self.dock_detalles_puntos.setFeatures(
            QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetFloatable | QDockWidget.DockWidgetClosable
        )

        puntos_widget = QWidget()
        puntos_layout = QVBoxLayout(puntos_widget)
        puntos_layout.setContentsMargins(8, 8, 8, 8)

        puntos_layout.addWidget(QLabel("Puntos (de la capa seleccionada)"))
        self.btn_refrescar_puntos = QPushButton("Refrescar")
        puntos_layout.addWidget(self.btn_refrescar_puntos)

        self.detalles_points_table = QTableWidget(0, 5)
        self.detalles_points_table.setHorizontalHeaderLabels(["#", "Nombre", "X", "Y", "Z"])
        self.detalles_points_table.verticalHeader().setVisible(False)
        self.detalles_points_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.detalles_points_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.detalles_points_table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.detalles_points_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.detalles_points_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.detalles_points_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.detalles_points_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.detalles_points_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
        puntos_layout.addWidget(self.detalles_points_table, 1)

        zoom_row = QHBoxLayout()
        self.btn_zoom_punto = QPushButton("Centrar en punto")
        zoom_row.addWidget(self.btn_zoom_punto)
        puntos_layout.addLayout(zoom_row)


        puntos_layout.addWidget(QLabel("Uniones"))
        extra_row = QHBoxLayout()
        self.btn_add_union = QPushButton("Añadir unión (2 puntos)")
        self.btn_del_union = QPushButton("Borrar unión seleccionada")
        extra_row.addWidget(self.btn_add_union)
        extra_row.addWidget(self.btn_del_union)
        puntos_layout.addLayout(extra_row)

        self.detalles_uniones_table = QTableWidget(0, 6)
        self.detalles_uniones_table.setHorizontalHeaderLabels(["De", "A", "Unir", "d3d", "dXY", "dZ"])
        self.detalles_uniones_table.verticalHeader().setVisible(False)
        self.detalles_uniones_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.detalles_uniones_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.detalles_uniones_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.detalles_uniones_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.detalles_uniones_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.detalles_uniones_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.detalles_uniones_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.detalles_uniones_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.detalles_uniones_table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeToContents)
        puntos_layout.addWidget(self.detalles_uniones_table, 1)

        colors_row = QHBoxLayout()
        self.btn_color_puntos = QPushButton("Color puntos")
        self.btn_color_lineas = QPushButton("Color líneas")
        colors_row.addWidget(self.btn_color_puntos)
        colors_row.addWidget(self.btn_color_lineas)
        puntos_layout.addLayout(colors_row)

        self.dock_detalles_puntos.setWidget(puntos_widget)
        self.addDockWidget(Qt.RightDockWidgetArea, self.dock_detalles_puntos)
        self.dock_detalles_puntos.setMinimumWidth(320)
        self.dock_detalles_puntos.hide()
        self.dock_detalles_puntos.visibilityChanged.connect(self.on_detalles_puntos_visibility_changed)

        # =========================
        # DETALLES DE ÁNGULOS (DOCK)
        # =========================
        self.dock_detalles_angulos = QDockWidget("Detalles de ángulos", self)
        self.dock_detalles_angulos.setAllowedAreas(Qt.LeftDockWidgetArea | Qt.RightDockWidgetArea)
        self.dock_detalles_angulos.setFeatures(
            QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetFloatable | QDockWidget.DockWidgetClosable
        )

        ang_widget = QWidget()
        ang_layout = QVBoxLayout(ang_widget)
        ang_layout.setContentsMargins(8, 8, 8, 8)

        self.lbl_angulos_context = QLabel("Selecciona una capa para ver sus ángulos.")
        self.lbl_angulos_context.setWordWrap(True)
        ang_layout.addWidget(self.lbl_angulos_context)

        btn_row_ang = QHBoxLayout()
        self.btn_refresh_angulos = QPushButton("Actualizar")
        self.btn_center_angulo = QPushButton("Centrar en ángulo")
        self.btn_delete_angulo = QPushButton("Borrar ángulo")
        btn_row_ang.addWidget(self.btn_refresh_angulos)
        btn_row_ang.addStretch(1)
        btn_row_ang.addWidget(self.btn_center_angulo)
        btn_row_ang.addWidget(self.btn_delete_angulo)
        ang_layout.addLayout(btn_row_ang)

        self.detalles_angulos_table = QTableWidget(0, 4)
        self.detalles_angulos_table.setHorizontalHeaderLabels(["A", "B", "C", "Ángulo"])
        self.detalles_angulos_table.verticalHeader().setVisible(False)
        self.detalles_angulos_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.detalles_angulos_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.detalles_angulos_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.detalles_angulos_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.detalles_angulos_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.detalles_angulos_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.detalles_angulos_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        ang_layout.addWidget(self.detalles_angulos_table, 1)

        self.dock_detalles_angulos.setWidget(ang_widget)
        self.addDockWidget(Qt.RightDockWidgetArea, self.dock_detalles_angulos)
        self.dock_detalles_angulos.setMinimumWidth(320)
        self.dock_detalles_angulos.hide()
        self.dock_detalles_angulos.visibilityChanged.connect(self.on_detalles_angulos_visibility_changed)

        # =========================
        # BACKEND
        # =========================
        self.conn = conectar_bd()
        self._update_db_status()
        self.visor = Visor3D(self.plotter, {"performance_debug": True})
        self.historial = HistorialConsultas()
        self.query_thread = None
        self.query_worker = None
        self.query_en_curso = False

        self._angle_role_selection = None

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
        self.action_inspeccion.toggled.connect(self.on_toggle_inspeccion)
        self.action_modo_angulo.toggled.connect(self.on_toggle_modo_angulo)
        self.action_limpiar_mediciones.triggered.connect(self.on_limpiar_mediciones)
        self.action_export_mediciones.triggered.connect(self.on_export_mediciones_csv)
        self.action_export_capa.triggered.connect(self.on_export_capa_csv)
        self.action_toggle_detalles.triggered.connect(self.on_toggle_detalles)
        self.action_toggle_detalles_puntos.triggered.connect(self.on_toggle_detalles_puntos)
        self.action_toggle_detalles_angulos.triggered.connect(self.on_toggle_detalles_angulos)
        self.btn_color_puntos.clicked.connect(self.on_color_puntos_inspeccion)
        self.btn_color_lineas.clicked.connect(self.on_color_lineas_inspeccion)
        self.btn_refrescar_puntos.clicked.connect(self.on_refrescar_puntos)
        self.detalles_points_table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.btn_zoom_punto.clicked.connect(self.on_zoom_punto_tabla)
        self.detalles_points_table.itemDoubleClicked.connect(self.on_zoom_punto_tabla)
        self.btn_add_union.clicked.connect(self.on_add_union)
        self.btn_del_union.clicked.connect(self.on_del_union)
        self.detalles_uniones_table.itemChanged.connect(self.on_uniones_item_changed)
        self.detalles_points_table.customContextMenuRequested.connect(self.on_points_context_menu)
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

        self.btn_refresh_angulos.clicked.connect(self.on_refrescar_angulos)
        self.btn_center_angulo.clicked.connect(self.on_centrar_angulo)
        self.btn_delete_angulo.clicked.connect(self.on_borrar_angulo)
        self.detalles_angulos_table.itemDoubleClicked.connect(self.on_centrar_angulo)

    def _setup_sidebar(self):
        self.sidebar = QToolBar("Sidebar")
        self.sidebar.setOrientation(Qt.Vertical)
        self.sidebar.setMovable(False)
        self.sidebar.setFloatable(False)
        self.sidebar.setIconSize(QSize(24, 24))
        self.addToolBar(Qt.LeftToolBarArea, self.sidebar)

        self.btn_database = QToolButton()
        self.btn_database.setToolTip("Database")
        self.btn_database.setPopupMode(QToolButton.InstantPopup)
        self.btn_database.setToolButtonStyle(Qt.ToolButtonIconOnly)
        self.btn_database.setIcon(self.style().standardIcon(QStyle.SP_DriveHDIcon))

        self.menu_database = QMenu(self)
        self.action_db_config = QAction("Conexión (config.json)...", self)
        self.action_db_schema = QAction("Tablas y atributos...", self)
        self.menu_database.addAction(self.action_db_config)
        self.menu_database.addAction(self.action_db_schema)

        self.btn_database.setMenu(self.menu_database)
        self.sidebar.addWidget(self.btn_database)

        self.action_db_config.triggered.connect(self.on_db_config)
        self.action_db_schema.triggered.connect(self.on_db_schema)

        self._update_db_status()

    def on_db_config(self):
        dialog = configVentanaBD(self)
        dialog.connection_applied.connect(self._apply_db_config)
        dialog.setAttribute(Qt.WA_DeleteOnClose, True)
        self._db_config_dialog = dialog
        dialog.show()

    def _apply_db_config(self, cfg):
        if getattr(self, "query_en_curso", False):
            QMessageBox.warning(self, "Aviso", "No se puede cambiar la conexión mientras hay una consulta en curso.")
            return

        new_kwargs = cfg.to_psycopg2_kwargs()
        try:
            new_conn = conectar_bd_config(new_kwargs)
        except Exception as exc:
            QMessageBox.critical(self, "Error", f"No se pudo conectar con la configuración indicada:\n{exc}")
            return

        old_conn = getattr(self, "conn", None)
        self.conn = new_conn
        try:
            if old_conn is not None:
                cerrar_bd(old_conn)
        except Exception:
            pass

        self._update_db_status()

    def on_db_schema(self):
        if getattr(self, "conn", None) is None:
            QMessageBox.warning(self, "Aviso", "No hay conexión activa a la base de datos.")
            return

        dialog = esquemaBDD(self.conn, sql_target=self.sql_input, parent=self)
        dialog.setAttribute(Qt.WA_DeleteOnClose, True)
        self._db_schema_dialog = dialog
        dialog.show()

    def _update_db_status(self):
        try:
            cfg = cargar_db_config()
        except Exception:
            cfg = {}

        active = get_db_perfil_activo()
        host = cfg.get("host", "?")
        port = cfg.get("port", "?")
        db = cfg.get("dbname", "?")
        prefix = f"[{active}] " if active else ""

        status = "OFF"
        latency = ""
        conn = getattr(self, "conn", None)
        if conn is not None:
            try:
                t0 = time.perf_counter()
                with conn.cursor() as cursor:
                    cursor.execute("SELECT 1;")
                    cursor.fetchone()
                dt_ms = int((time.perf_counter() - t0) * 1000)
                status = "OK"
                latency = f" ({dt_ms}ms)"
            except Exception:
                status = "ERR"

        self.lbl_db_status.setText(f"{prefix}{host}:{port}/{db}  [{status}]{latency}")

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
            self.actualizar_detalles_capa(None)
            self.actualizar_detalles_puntos(None)
            self.visor.set_capa_activa(None)
            return
        self.visor.set_capa_activa(index)
        self.actualizar_detalles_capa(index)
        self.actualizar_detalles_puntos(index)
        self.statusBar().showMessage(f"Capa seleccionada: {index + 1}", 2000)

    def actualizar_detalles_capa(self, index):
        if index is None:
            self.detalles_table.setRowCount(0)
            self.detalles_sql.setPlainText("")
            return

        capa = self.visor.capas[index]
        metadata = capa.metadata or {}

        rows = []
        rows.append(("Capa", str(index + 1)))
        rows.append(("Tipo", str(metadata.get("Tipo", capa.tipo))))
        rows.append(("Visible", "Sí" if capa.visible else "No"))

        for clave, valor in metadata.items():
            if clave == "Tipo":
                continue
            rows.append((str(clave), str(valor)))

        self.detalles_table.setRowCount(len(rows))
        for r, (k, v) in enumerate(rows):
            self.detalles_table.setItem(r, 0, QTableWidgetItem(k))
            self.detalles_table.setItem(r, 1, QTableWidgetItem(v))

        self.detalles_sql.setPlainText(capa.sql or "")

    def actualizar_detalles_puntos(self, index):
        if index is None:
            self.detalles_points_table.setRowCount(0)
            self.detalles_uniones_table.setRowCount(0)
            return
        self.actualizar_inspeccion_capa(index)

    def actualizar_inspeccion_capa(self, index):
        pts_info = self.visor.get_inspection_points_info_for_layer(index)
        pts = [p["pt"] for p in pts_info]
        names = [p.get("name") or "" for p in pts_info]
        segs = self.visor.get_inspection_segments_for_layer(index)
        edges = self.visor.get_inspection_extra_edges_for_layer(index)
        self._uniones_row_map = []

        self.detalles_points_table.setRowCount(len(pts_info))
        for i, info in enumerate(pts_info, start=1):
            p = info["pt"]
            self.detalles_points_table.setItem(i - 1, 0, QTableWidgetItem(str(i)))
            self.detalles_points_table.setItem(i - 1, 1, QTableWidgetItem(info.get("name") or ""))
            self.detalles_points_table.setItem(i - 1, 2, QTableWidgetItem(f"{float(p[0]):.6f}"))
            self.detalles_points_table.setItem(i - 1, 3, QTableWidgetItem(f"{float(p[1]):.6f}"))
            self.detalles_points_table.setItem(i - 1, 4, QTableWidgetItem(f"{float(p[2]):.6f}"))

        # Uniones: consecutivas + extra en una sola tabla
        self.detalles_uniones_table.blockSignals(True)
        total = max(0, len(pts) - 1) + len(edges)
        self.detalles_uniones_table.setRowCount(total)

        row_out = 0
        for seg_idx in range(max(0, len(pts) - 1)):
            n1 = names[seg_idx].strip()
            n2 = names[seg_idx + 1].strip()
            de_txt = f"{seg_idx + 1}" + (f" ({n1})" if n1 else "")
            a_txt = f"{seg_idx + 2}" + (f" ({n2})" if n2 else "")
            self.detalles_uniones_table.setItem(row_out, 0, QTableWidgetItem(de_txt))
            self.detalles_uniones_table.setItem(row_out, 1, QTableWidgetItem(a_txt))
            item = QTableWidgetItem("")
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if segs[seg_idx] else Qt.Unchecked)
            self.detalles_uniones_table.setItem(row_out, 2, item)

            p1 = np.array(pts[seg_idx], dtype=float)
            p2 = np.array(pts[seg_idx + 1], dtype=float)
            vec = p2 - p1
            dx, dy, dz = float(vec[0]), float(vec[1]), float(vec[2])
            d_xy = float(np.sqrt(dx * dx + dy * dy))
            d_3d = float(np.sqrt(dx * dx + dy * dy + dz * dz))
            self.detalles_uniones_table.setItem(row_out, 3, QTableWidgetItem(f"{d_3d:.6f}"))
            self.detalles_uniones_table.setItem(row_out, 4, QTableWidgetItem(f"{d_xy:.6f}"))
            self.detalles_uniones_table.setItem(row_out, 5, QTableWidgetItem(f"{dz:.6f}"))

            self._uniones_row_map.append(("segment", seg_idx))
            row_out += 1

        for edge_idx, e in enumerate(edges):
            a = int(e["a"])
            b = int(e["b"])
            n1 = names[a].strip() if 0 <= a < len(names) else ""
            n2 = names[b].strip() if 0 <= b < len(names) else ""
            de_txt = f"{a + 1}" + (f" ({n1})" if n1 else "")
            a_txt = f"{b + 1}" + (f" ({n2})" if n2 else "")
            self.detalles_uniones_table.setItem(row_out, 0, QTableWidgetItem(de_txt))
            self.detalles_uniones_table.setItem(row_out, 1, QTableWidgetItem(a_txt))
            chk = QTableWidgetItem("")
            chk.setFlags(chk.flags() | Qt.ItemIsUserCheckable)
            chk.setCheckState(Qt.Checked if e.get("enabled", True) else Qt.Unchecked)
            self.detalles_uniones_table.setItem(row_out, 2, chk)

            p1 = np.array(pts[a], dtype=float)
            p2 = np.array(pts[b], dtype=float)
            vec = p2 - p1
            dx, dy, dz = float(vec[0]), float(vec[1]), float(vec[2])
            d_xy = float(np.sqrt(dx * dx + dy * dy))
            d_3d = float(np.sqrt(dx * dx + dy * dy + dz * dz))
            self.detalles_uniones_table.setItem(row_out, 3, QTableWidgetItem(f"{d_3d:.6f}"))
            self.detalles_uniones_table.setItem(row_out, 4, QTableWidgetItem(f"{d_xy:.6f}"))
            self.detalles_uniones_table.setItem(row_out, 5, QTableWidgetItem(f"{dz:.6f}"))

            self._uniones_row_map.append(("extra", edge_idx))
            row_out += 1

        self.detalles_uniones_table.blockSignals(False)

        # Connect change handler once (idempotent)
        try:
            self.detalles_uniones_table.itemChanged.disconnect(self.on_uniones_item_changed)
        except Exception:
            pass
        self.detalles_uniones_table.itemChanged.connect(self.on_uniones_item_changed)

    def on_points_context_menu(self, pos):
        layer_index = self.lista_capas.currentRow()
        if layer_index < 0 or layer_index >= len(self.visor.capas):
            return
        row = self.detalles_points_table.rowAt(pos.y())
        if row < 0:
            return

        menu = QMenu(self)
        action_rename = menu.addAction("Renombrar punto")
        action_delete = menu.addAction("Borrar punto")
        chosen = menu.exec(self.detalles_points_table.viewport().mapToGlobal(pos))
        if chosen == action_rename:
            current_item = self.detalles_points_table.item(row, 1)
            current_name = current_item.text() if current_item else ""
            new_name, ok = QInputDialog.getText(self, "Renombrar punto", "Nombre:", text=current_name)
            if ok:
                self.visor.rename_inspection_point(layer_index, row, new_name)
                self.actualizar_detalles_puntos(layer_index)
        elif chosen == action_delete:
            self.visor.delete_inspection_point(layer_index, row)
            self.actualizar_detalles_puntos(layer_index)

    def on_export_mediciones_csv(self):
        path, _ = QFileDialog.getSaveFileName(self, "Exportar mediciones", "mediciones.csv", "CSV (*.csv)")
        if not path:
            return

        try:
            with open(path, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow([
                    "row_type", "layer", "index_from", "index_to", "name_from", "name_to",
                    "x1", "y1", "z1", "x2", "y2", "z2", "dx", "dy", "dz", "d_xy", "d_3d", "enabled"
                ])

                for layer_index in range(len(self.visor.capas)):
                    pts_info = self.visor.get_inspection_points_info_for_layer(layer_index)
                    pts = [np.array(p["pt"], dtype=float) for p in pts_info]
                    segs = self.visor.get_inspection_segments_for_layer(layer_index)

                    for i, info in enumerate(pts_info, start=1):
                        p = np.array(info["pt"], dtype=float)
                        w.writerow([
                            "POINT", layer_index + 1, i, "", info.get("name") or "", "",
                            float(p[0]), float(p[1]), float(p[2]),
                            "", "", "", "", "", "", "", "", ""
                        ])

                    for i in range(max(0, len(pts) - 1)):
                        p1 = pts[i]
                        p2 = pts[i + 1]
                        vec = p2 - p1
                        dx, dy, dz = float(vec[0]), float(vec[1]), float(vec[2])
                        d_xy = float(np.sqrt(dx * dx + dy * dy))
                        d_3d = float(np.sqrt(dx * dx + dy * dy + dz * dz))
                        enabled = bool(segs[i]) if i < len(segs) else True
                        w.writerow([
                            "SEGMENT", layer_index + 1, i + 1, i + 2,
                            pts_info[i].get("name") or "", pts_info[i + 1].get("name") or "",
                            float(p1[0]), float(p1[1]), float(p1[2]),
                            float(p2[0]), float(p2[1]), float(p2[2]),
                            dx, dy, dz, d_xy, d_3d, int(enabled)
                        ])
        except Exception as exc:
            QMessageBox.critical(self, "Exportar", f"No se pudieron exportar las mediciones:\n{exc}")
            return

        QMessageBox.information(self, "Exportar", f"Mediciones exportadas a:\n{path}")

    def on_export_capa_csv(self):
        layer_index = self.lista_capas.currentRow()
        if layer_index < 0 or layer_index >= len(self.visor.capas):
            QMessageBox.information(self, "Exportar", "Selecciona una capa primero.")
            return

        path, _ = QFileDialog.getSaveFileName(self, "Exportar capa", "capa.csv", "CSV (*.csv)")
        if not path:
            return

        items = self.visor.get_layer_polydata_items(layer_index)
        if not items:
            QMessageBox.information(self, "Exportar", "No se pudo extraer geometría de la capa.")
            return

        try:
            with open(path, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(["subtype", "point_index", "x", "y", "z"])
                for subtype, poly in items:
                    pts = np.asarray(poly.points)
                    for i, p in enumerate(pts):
                        w.writerow([subtype, i, float(p[0]), float(p[1]), float(p[2])])
        except Exception as exc:
            QMessageBox.critical(self, "Exportar", f"No se pudo exportar la capa:\n{exc}")
            return

        QMessageBox.information(self, "Exportar", f"Capa exportada a:\n{path}")

    def on_uniones_item_changed(self, item):
        # Column 2 holds the checkbox.
        if item.column() != 2:
            return
        layer_index = self.lista_capas.currentRow()
        if layer_index < 0 or layer_index >= len(self.visor.capas):
            return
        row = item.row()
        mapping = getattr(self, "_uniones_row_map", None) or []
        if row < 0 or row >= len(mapping):
            return
        kind, idx = mapping[row]
        enabled = item.checkState() == Qt.Checked
        if kind == "segment":
            self.visor.set_inspection_segment_enabled(layer_index, idx, enabled)
        elif kind == "extra":
            self.visor.set_inspection_extra_edge_enabled(layer_index, idx, enabled)
        self.actualizar_detalles_puntos(layer_index)

    def _qcolor_to_pyvista(self, qcolor):
        return (qcolor.red() / 255.0, qcolor.green() / 255.0, qcolor.blue() / 255.0)
    
    def on_zoom_punto_tabla(self, *args):
        layer_index = self.lista_capas.currentRow()
        if layer_index < 0 or layer_index >= len(self.visor.capas):
            return
        row = self.detalles_points_table.currentRow()
        if row < 0:
            return
        pts = self.visor.get_inspection_points_for_layer(layer_index)
        if row >= len(pts):
            return
        self.visor.zoom_en_punto(pts[row])

    def on_add_union(self):
        layer_index = self.lista_capas.currentRow()
        if layer_index < 0 or layer_index >= len(self.visor.capas):
            QMessageBox.information(self, "Uniones", "Selecciona una capa primero.")
            return
        selected = sorted({i.row() for i in self.detalles_points_table.selectionModel().selectedRows()})
        if len(selected) != 2:
            QMessageBox.information(self, "Uniones", "Selecciona exactamente 2 puntos en la tabla.")
            return
        a, b = selected[0], selected[1]
        if not self.visor.add_inspection_extra_edge(layer_index, a, b):
            QMessageBox.warning(self, "Uniones", "No se pudo añadir la unión.")
        self.actualizar_detalles_puntos(layer_index)

    def on_del_union(self):
        layer_index = self.lista_capas.currentRow()
        if layer_index < 0 or layer_index >= len(self.visor.capas):
            return
        row = self.detalles_uniones_table.currentRow()
        if row < 0:
            QMessageBox.information(self, "Uniones", "Selecciona una unión primero.")
            return

        mapping = getattr(self, "_uniones_row_map", None) or []
        if row >= len(mapping):
            return
        kind, idx = mapping[row]
        if kind != "extra":
            QMessageBox.information(self, "Uniones", "Solo se pueden borrar las uniones añadidas (no las consecutivas).")
            return

        self.visor.delete_inspection_extra_edge(layer_index, idx)
        self.actualizar_detalles_puntos(layer_index)

    def on_color_puntos_inspeccion(self):
        color = QColorDialog.getColor(parent=self)
        if color.isValid():
            self.visor.set_colores_inspeccion(point_color=self._qcolor_to_pyvista(color))

    def on_color_lineas_inspeccion(self):
        color = QColorDialog.getColor(parent=self)
        if color.isValid():
            self.visor.set_colores_inspeccion(line_color=self._qcolor_to_pyvista(color))

    def on_refrescar_puntos(self):
        index = self.lista_capas.currentRow()
        if index < 0 or index >= len(self.visor.capas):
            QMessageBox.information(self, "Detalles puntos", "Selecciona una capa primero.")
            return
        self.actualizar_detalles_puntos(index)

    def ensure_detalles_docked(self):
        if self.dock_detalles.isFloating():
            self.dock_detalles.setFloating(False)
        self.addDockWidget(Qt.RightDockWidgetArea, self.dock_detalles)

    def on_toggle_detalles(self, checked):
        if checked:
            self.ensure_detalles_docked()
            self.dock_detalles.show()
            self.dock_detalles.raise_()
        else:
            self.dock_detalles.hide()

    def on_detalles_visibility_changed(self, visible):
        # Si el usuario cierra el dock con la X, actualizamos el toggle del toolbar.
        self.action_toggle_detalles.blockSignals(True)
        self.action_toggle_detalles.setChecked(visible)
        self.action_toggle_detalles.blockSignals(False)

    def ensure_detalles_puntos_docked(self):
        if self.dock_detalles_puntos.isFloating():
            self.dock_detalles_puntos.setFloating(False)
        self.addDockWidget(Qt.RightDockWidgetArea, self.dock_detalles_puntos)

    def on_toggle_detalles_puntos(self, checked):
        if checked:
            self.ensure_detalles_puntos_docked()
            self.dock_detalles_puntos.show()
            self.dock_detalles_puntos.raise_()
        else:
            self.dock_detalles_puntos.hide()

    def on_detalles_puntos_visibility_changed(self, visible):
        self.action_toggle_detalles_puntos.blockSignals(True)
        self.action_toggle_detalles_puntos.setChecked(visible)
        self.action_toggle_detalles_puntos.blockSignals(False)

    def ensure_detalles_angulos_docked(self):
        if self.dock_detalles_angulos.isFloating():
            self.dock_detalles_angulos.setFloating(False)
        self.addDockWidget(Qt.RightDockWidgetArea, self.dock_detalles_angulos)

    def on_toggle_detalles_angulos(self, checked):
        if checked:
            self.ensure_detalles_angulos_docked()
            self.dock_detalles_angulos.show()
            self.dock_detalles_angulos.raise_()
            self.actualizar_detalles_angulos(self.lista_capas.currentRow())
        else:
            self.dock_detalles_angulos.hide()

    def on_detalles_angulos_visibility_changed(self, visible):
        self.action_toggle_detalles_angulos.blockSignals(True)
        self.action_toggle_detalles_angulos.setChecked(visible)
        self.action_toggle_detalles_angulos.blockSignals(False)

    def actualizar_detalles_angulos(self, index):
        if index is None or index < 0 or index >= len(self.visor.capas):
            self.lbl_angulos_context.setText("Selecciona una capa para ver sus ángulos.")
            self.detalles_angulos_table.setRowCount(0)
            return

        self.lbl_angulos_context.setText(f"Capa seleccionada: {index + 1}")
        angles = self.visor.lista_angulos(index)
        self.detalles_angulos_table.setRowCount(len(angles))
        for r, ang in enumerate(angles):
            self.detalles_angulos_table.setItem(r, 0, QTableWidgetItem(str(int(ang["a"]) + 1)))
            self.detalles_angulos_table.setItem(r, 1, QTableWidgetItem(str(int(ang["b"]) + 1)))
            self.detalles_angulos_table.setItem(r, 2, QTableWidgetItem(str(int(ang["c"]) + 1)))
            self.detalles_angulos_table.setItem(r, 3, QTableWidgetItem(f"{float(ang['angle']):.2f}"))

    def on_refrescar_angulos(self):
        self.actualizar_detalles_angulos(self.lista_capas.currentRow())

    def on_centrar_angulo(self, *args):
        layer_index = self.lista_capas.currentRow()
        if layer_index < 0 or layer_index >= len(self.visor.capas):
            return
        row = self.detalles_angulos_table.currentRow()
        if row < 0:
            return
        angles = self.visor.lista_angulos(layer_index)
        if row >= len(angles):
            return
        b = int(angles[row]["b"])
        pts = self.visor.get_inspection_points_for_layer(layer_index)
        if 0 <= b < len(pts):
            self.visor.zoom_en_punto(pts[b])

    def on_borrar_angulo(self):
        layer_index = self.lista_capas.currentRow()
        if layer_index < 0 or layer_index >= len(self.visor.capas):
            return
        row = self.detalles_angulos_table.currentRow()
        if row < 0:
            QMessageBox.information(self, "Ángulos", "Selecciona un ángulo primero.")
            return
        self.visor.eliminar_angulo(layer_index, row)
        self.actualizar_detalles_angulos(layer_index)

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

    def on_toggle_inspeccion(self, enabled):
        if enabled and getattr(self, "action_modo_angulo", None) is not None:
            self.action_modo_angulo.blockSignals(True)
            self.action_modo_angulo.setChecked(False)
            self.action_modo_angulo.blockSignals(False)
        self.visor.set_modo_inspeccion(enabled)
        self.statusBar().showMessage(
            "Modo inspección activado (click izquierdo)" if enabled else "Modo inspección desactivado",
            3000
        )

    def on_toggle_modo_angulo(self, enabled):
        if enabled and getattr(self, "action_inspeccion", None) is not None:
            self.action_inspeccion.blockSignals(True)
            self.action_inspeccion.setChecked(False)
            self.action_inspeccion.blockSignals(False)
        self.visor.set_modo_angulo(enabled)
        self.statusBar().showMessage(
            "Modo ángulo activado (3 clicks sobre puntos existentes)" if enabled else "Modo ángulo desactivado",
            3000
        )

    def on_limpiar_mediciones(self):
        self.visor.limpiar_inspeccion()
        self.actualizar_detalles_puntos(self.lista_capas.currentRow() if self.lista_capas.currentRow() >= 0 else None)
        self.statusBar().showMessage("Mediciones limpiadas", 2000)
        self.actualizar_detalles_angulos(self.lista_capas.currentRow() if self.lista_capas.currentRow() >= 0 else None)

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
