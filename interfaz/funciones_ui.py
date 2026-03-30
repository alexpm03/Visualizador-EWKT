from PySide6.QtWidgets import QMessageBox, QListWidgetItem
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
        item.setIcon(self.icon_visible if visible else self.icon_oculto)

        self.visor.toggle_capa(index)

    def agregar_capa(self, nombre):
        item = QListWidgetItem(nombre)
        item.setIcon(self.icon_visible)
        item.setData(Qt.UserRole, True)
        item.setToolTip("Click en el icono para mostrar/ocultar")
        self.lista_capas.addItem(item)

    def borrar_capa(self, index):
        if index is None:
            return
        self.visor.borrar_capa(index)
        self.lista_capas.takeItem(index)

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