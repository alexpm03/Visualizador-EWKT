from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)


class tablaAngulos(QDialog):
    def __init__(self, main_window, parent=None):
        super().__init__(parent)
        self.main_window = main_window
        self.setWindowTitle("Detalles de ángulos")
        self.setModal(False)
        self.setWindowModality(Qt.NonModal)
        self.resize(520, 420)

        root = QVBoxLayout(self)

        self.lbl_context = QLabel("")
        self.lbl_context.setWordWrap(True)
        root.addWidget(self.lbl_context)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["A", "B", "C", "Ángulo"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.horizontalHeader().setStretchLastSection(True)
        root.addWidget(self.table, 1)

        btn_row = QHBoxLayout()
        self.btn_refresh = QPushButton("Actualizar")
        self.btn_center = QPushButton("Centrar en ángulo")
        self.btn_delete = QPushButton("Borrar ángulo")
        btn_row.addWidget(self.btn_refresh)
        btn_row.addStretch(1)
        btn_row.addWidget(self.btn_center)
        btn_row.addWidget(self.btn_delete)
        root.addLayout(btn_row)

        close_box = QDialogButtonBox(QDialogButtonBox.Close)
        close_box.rejected.connect(self.close)
        close_box.accepted.connect(self.close)
        root.addWidget(close_box)

        self.btn_refresh.clicked.connect(self.refrescar)
        self.btn_center.clicked.connect(self.centro_seleccionado)
        self.btn_delete.clicked.connect(self.eliminar_seleccionado)

        self.refrescar()

    def indice_capa_actual(self) -> int | None:
        idx = self.main_window.lista_capas.currentRow()
        if idx is None or idx < 0 or idx >= len(self.main_window.visor.capas):
            return None
        return idx

    def refrescar(self):
        layer_index = self.indice_capa_actual()
        if layer_index is None:
            self.lbl_context.setText("Selecciona una capa para ver sus ángulos.")
            self.table.setRowCount(0)
            return

        self.lbl_context.setText(f"Capa seleccionada: {layer_index + 1}")
        angles = self.main_window.visor.list_angles(layer_index)
        self.table.setRowCount(len(angles))
        for r, ang in enumerate(angles):
            self.table.setItem(r, 0, QTableWidgetItem(str(int(ang["a"]) + 1)))
            self.table.setItem(r, 1, QTableWidgetItem(str(int(ang["b"]) + 1)))
            self.table.setItem(r, 2, QTableWidgetItem(str(int(ang["c"]) + 1)))
            self.table.setItem(r, 3, QTableWidgetItem(f"{float(ang['angle']):.2f}"))
        self.table.resizeColumnsToContents()

    def centro_seleccionado(self):
        indice_capa = self.indice_capa_actual()
        if indice_capa is None:
            return
        row = self.table.currentRow()
        if row < 0:
            return
        angulos = self.main_window.visor.list_angles(indice_capa)
        if row >= len(angulos):
            return
        b = int(angulos[row]["b"])
        puntos = self.main_window.visor.get_inspection_points_for_layer(indice_capa)
        if 0 <= b < len(puntos):
            self.main_window.visor.zoom_to_point(puntos[b])

    def eliminar_seleccionado(self):
        indice_capa = self.indice_capa_actual()
        if indice_capa is None:
            return
        row = self.table.currentRow()
        if row < 0:
            return
        ok = self.main_window.visor.delete_angle(indice_capa, row)
        if not ok:
            QMessageBox.information(self, "Ángulos", "No se pudo borrar el ángulo seleccionado.")
        self.refrescar()

