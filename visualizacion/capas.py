from PySide6.QtGui import QColor


class Capa:
    def __init__(self, tipo, actores, sql=None, metadata=None):
        """
        tipo: 'POLYGON', 'POINT', 'LINESTRING'
        actores:
            - actor (para POLYGON / POINT)
            - dict {'directo': actor, 'reflejado': actor, 'difractado': actor}
        """
        self.tipo = tipo
        self.sql = sql
        self.actores = actores
        self.metadata = metadata or {}
        self.visible = True
        self.opacidad = 1.0

    # -------------------------
    # Visibilidad
    # -------------------------
    def set_visible(self, visible: bool):
        self.visible = visible

        if self.tipo == "LINESTRING":
            for actor in self.actores.values():
                if actor:
                    actor.SetVisibility(visible)
        else:
            self.actores.SetVisibility(visible)

    def toggle_visible(self):
        self.set_visible(not self.visible)

    # -------------------------
    # Opacidad
    # -------------------------
    def set_opacidad(self, opacidad: float):
        self.opacidad = opacidad

        if self.tipo == "LINESTRING":
            for actor in self.actores.values():
                if actor:
                    actor.GetProperty().SetOpacity(opacidad)
        else:
            self.actores.GetProperty().SetOpacity(opacidad)

    # -------------------------
    # Color
    # -------------------------
    def set_color(self, color: QColor):
        r = color.red() / 255
        g = color.green() / 255
        b = color.blue() / 255

        if self.tipo == "LINESTRING":
            for actor in self.actores.values():
                if actor:
                    actor.GetProperty().SetColor(r, g, b)
        else:
            self.actores.GetProperty().SetColor(r, g, b)

    # -------------------------
    # Eliminar
    # -------------------------
    def remove(self, plotter):
        if self.tipo == "LINESTRING":
            for actor in self.actores.values():
                if actor:
                    plotter.remove_actor(actor)
        else:
            plotter.remove_actor(self.actores)
