from PySide6.QtWidgets import QWidget, QHBoxLayout, QToolButton, QPushButton, QMenu


class LayerItemWidget(QWidget):
    """
    Small per-layer row widget for the layers list.
    It delegates actions back to the MainWindow to keep behavior centralized.
    """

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
        self.btn_menu.setText("â‹¯")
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

