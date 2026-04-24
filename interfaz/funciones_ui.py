from PySide6.QtWidgets import QMessageBox, QListWidgetItem, QInputDialog
from PySide6.QtCore import Qt


class FuncionesUI:
    def __init__(self, visor, lista_capas, icon_visible, icon_oculto, parent=None):
        self.visor = visor
        self.lista_capas = lista_capas
        self.icon_visible = icon_visible
        self.icon_oculto = icon_oculto
        self.parent = parent
        self._last_x = 0
        self._last_z = 0

    # =========================
    # CAPAS
    # =========================
    def capa_seleccionada(self):
        index = self.lista_capas.currentRow()
        if index < 0:
            QMessageBox.warning(self.parent, "Aviso", "Selecciona una capa primero")
            return None
        return index

    def toggle_capa_click(self, item):
        index = self.lista_capas.row(item)
        visible = item.data(Qt.UserRole)
        visible = not visible

        item.setData(Qt.UserRole, visible)
        # Icon is handled by the per-row LayerItemWidget; avoid duplicating it on the QListWidgetItem.

        self.visor.toggle_capa(index)

    def agregar_capa(self, nombre, tooltip=None):
        item = QListWidgetItem(nombre)
        item.setData(Qt.UserRole, True)
        item.setToolTip(tooltip or "Click en el icono para mostrar/ocultar")
        self.lista_capas.addItem(item)

    def borrar_capa(self, index):
        if index is None:
            return
        self.visor.borrar_capa(index)
        self.lista_capas.takeItem(index)

    def renombrar_capa(self, index):
        if index is None:
            return

        item = self.lista_capas.item(index)
        if item is None:
            return

        nuevo_nombre, ok = QInputDialog.getText(
            self.parent,
            "Renombrar capa",
            "Nuevo nombre de la capa:",
            text=item.text()
        )

        if ok and nuevo_nombre.strip():
            item.setText(nuevo_nombre.strip())

    def set_visibilidad_todas(self, visible):
        for index in range(self.lista_capas.count()):
            item = self.lista_capas.item(index)
            if item is None:
                continue

            item.setData(Qt.UserRole, visible)
            # Icon is handled by the per-row LayerItemWidget; avoid duplicating it on the QListWidgetItem.

            if index < len(self.visor.capas):
                self.visor.capas[index].set_visible(visible)

        self.visor.plotter.render()

    def borrar_todas_capas(self):
        while self.visor.capas:
            self.visor.borrar_capa(0)
        self.lista_capas.clear()

    # =========================
    # VISOR
    # =========================
    def cambiar_opacidad(self, valor):
        index = self.capa_seleccionada()
        if index is not None:
            self.visor.cambiar_opacidad(index, valor)

    def cambiar_color(self, color):
        index = self.capa_seleccionada()
        if index is not None and color.isValid():
            self.visor.cambiar_color(index, color)

    def filtrar_rayos(self, directo, reflejado, difractado):
        self.visor.filtrar_rayos(directo, reflejado, difractado)

    # =========================
    # CÁMARA
    # =========================
    def actualizar_cam_x(self, plotter, valor):
        cam = plotter.camera
        dx = valor / 10 - self._last_x

        cam.position = [cam.position[0] + dx, cam.position[1], cam.position[2]]
        cam.focal_point = [cam.focal_point[0] + dx, cam.focal_point[1], cam.focal_point[2]]

        self._last_x = valor / 10
        plotter.update()

    def actualizar_cam_z(self, plotter, valor):
        cam = plotter.camera
        dz = valor / 10 - self._last_z

        cam.position = [cam.position[0], cam.position[1], cam.position[2] + dz]
        cam.focal_point = [cam.focal_point[0], cam.focal_point[1], cam.focal_point[2] + dz]

        self._last_z = valor / 10
        plotter.update()
