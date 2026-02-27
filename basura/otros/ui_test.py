import sys
import psycopg2
import re
import pyvista as pv
import numpy as np

from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QListWidget, QPushButton, QTextEdit, QMessageBox
)

# -------------------------
# Configuración BD
# -------------------------
DB_CONFIG = {
    "host": "localhost",
    "port": 5432,
    "user": "postgres",
    "password": "clave",
    "dbname": "tfg_real"
}

# -------------------------
# Parser EWKT (suficiente para facets)
# -------------------------
def parse_ewkt(ewkt):
    if ewkt.startswith("SRID"):
        ewkt = ewkt.split(";", 1)[1]

    ewkt = ewkt.strip()
    match = re.match(r"^(\w+)( Z)?\s*\((.+)\)$", ewkt, re.DOTALL)
    if not match:
        raise ValueError("EWKT inválido")

    geom_type = match.group(1).upper()
    coords_text = match.group(3)
    coords_text = coords_text.replace("(", "").replace(")", "")

    points = []
    for pt in coords_text.split(","):
        nums = list(map(float, pt.strip().split()))
        if len(nums) == 2:
            nums.append(0.0)
        points.append(tuple(nums))

    return geom_type, points

# -------------------------
# Función de visualización PyVista
# -------------------------
def visualizar_pyvista(filas):
    plotter = pv.Plotter()
    for facetid, ewkt in filas:
        try:
            geom_type, points = parse_ewkt(ewkt)
            if not points:
                continue
            points_np = np.array(points)

            if geom_type == "POLYGON":
                faces = [len(points_np)] + list(range(len(points_np)))
                mesh = pv.PolyData(points_np, faces)
                plotter.add_mesh(mesh, color='red', opacity=0.5)

            elif geom_type == "LINESTRING":
                if np.all(points_np[0] == points_np[-1]):
                    points_np = points_np[:-1]
                plotter.add_lines(points_np, color='blue', width=2)

        except Exception as e:
            print(f"Error facetid {facetid}: {e}")

    plotter.show_bounds(
        grid='front',
        location='outer',
        all_edges=True,
        xtitle='X',
        ytitle='Y',
        ztitle='Z'
    )
    plotter.show()

# -------------------------
# Ventana principal
# -------------------------
class MainWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("TFG - Explorador de Figuras")
        self.resize(1000, 600)

        # Layout horizontal principal
        main_layout = QHBoxLayout()
        self.setLayout(main_layout)

        # Panel izquierdo: lista de figid
        left_panel = QVBoxLayout()
        main_layout.addLayout(left_panel, 1)

        self.label_list = QLabel("Selecciona una figura (figid):")
        self.list_figid = QListWidget()
        self.button_inspect = QPushButton("Inspeccionar figura")
        self.button_visualizar = QPushButton("Visualizar 3D")

        left_panel.addWidget(self.label_list)
        left_panel.addWidget(self.list_figid)
        left_panel.addWidget(self.button_inspect)
        left_panel.addWidget(self.button_visualizar)

        # Panel derecho: consola
        right_panel = QVBoxLayout()
        main_layout.addLayout(right_panel, 2)

        self.label_console = QLabel("Consola de visualización:")
        self.console = QTextEdit()
        self.console.setReadOnly(True)
        right_panel.addWidget(self.label_console)
        right_panel.addWidget(self.console)

        # Conexión BD
        self.conn = self.conectar_bd()
        self.cargar_figids()

        # Conexiones botones
        self.button_inspect.clicked.connect(self.visualizar_figura)
        self.button_visualizar.clicked.connect(self.visualizar_figura_3d)

    # -------------------------
    # Conectar a BD
    # -------------------------
    def conectar_bd(self):
        try:
            return psycopg2.connect(**DB_CONFIG)
        except Exception as e:
            QMessageBox.critical(self, "Error BD", str(e))
            sys.exit(1)

    # -------------------------
    # Cargar figid
    # -------------------------
    def cargar_figids(self):
        cur = self.conn.cursor()
        cur.execute("SELECT DISTINCT figid FROM facets ORDER BY figid;")
        rows = cur.fetchall()
        cur.close()
        self.list_figid.clear()
        for r in rows:
            self.list_figid.addItem(str(r[0]))

    # -------------------------
    # Mostrar info en consola
    # -------------------------
    def visualizar_figura(self):
        item = self.list_figid.currentItem()
        if not item:
            QMessageBox.warning(self, "Aviso", "Selecciona una figura")
            return

        figid = int(item.text())
        cur = self.conn.cursor()
        cur.execute(
            "SELECT facetid, ST_AsEWKT(geom) FROM facets WHERE figid=%s ORDER BY facetid;",
            (figid,)
        )
        rows = cur.fetchall()
        cur.close()

        if not rows:
            QMessageBox.warning(self, "Error", "Figura no encontrada")
            return

        self.console.clear()
        self.console.append(f"Figura ID: {figid}")
        self.console.append(f"Número de facetas: {len(rows)}\n")

        for facetid, ewkt in rows[:5]:
            try:
                geom_type, points = parse_ewkt(ewkt)
                self.console.append(f"FacetID {facetid}: {geom_type}, Vértices: {len(points)}")
            except Exception as e:
                self.console.append(f"FacetID {facetid}: Error al parsear EWKT ({e})")

        if len(rows) > 5:
            self.console.append("...")

    # -------------------------
    # Visualizar figura con PyVista
    # -------------------------
    def visualizar_figura_3d(self):
        item = self.list_figid.currentItem()
        if not item:
            QMessageBox.warning(self, "Aviso", "Selecciona una figura")
            return

        figid = int(item.text())
        cur = self.conn.cursor()
        cur.execute(
            "SELECT facetid, ST_AsEWKT(geom) FROM facets WHERE figid=%s ORDER BY facetid;",
            (figid,)
        )
        rows = cur.fetchall()
        cur.close()

        if not rows:
            QMessageBox.warning(self, "Error", "Figura no encontrada")
            return

        visualizar_pyvista(rows)

# -------------------------
# Main
# -------------------------
if __name__ == "__main__":
    app = QApplication(sys.argv)
    win = MainWindow()
    win.show()
    sys.exit(app.exec())
