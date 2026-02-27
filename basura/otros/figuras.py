# mostrar_figura.py
import psycopg2
import re
import numpy as np
import pyvista as pv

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
# Parser EWKT simplificado
# -------------------------
def parse_ewkt(ewkt):
    if ewkt.startswith("SRID"):
        ewkt = ewkt.split(";", 1)[1]

    ewkt = ewkt.strip()
    match = re.match(r"^(\w+)( Z)?\s*\((.+)\)$", ewkt, re.DOTALL)
    if not match:
        raise ValueError("EWKT inválido")

    geom_type = match.group(1).upper()
    coords_text = match.group(3).strip()

    # Eliminar paréntesis internos (anillos)
    coords_text = coords_text.replace("(", "").replace(")", "")
    points = []
    for pt in coords_text.split(","):
        nums = list(map(float, pt.strip().split()))
        if len(nums) == 2:
            nums.append(0.0)
        points.append(tuple(nums))

    return geom_type, np.array(points)


# -------------------------
# Función para obtener facetas de un figid
# -------------------------
def obtener_facetas(figid):
    conn = psycopg2.connect(**DB_CONFIG)
    cur = conn.cursor()
    cur.execute(
        "SELECT ST_AsEWKT(geom), facetid FROM facets WHERE figid=%s ORDER BY facetid;",
        (figid,)
    )
    filas = cur.fetchall()
    cur.close()
    conn.close()
    return filas


# -------------------------
# Función principal de visualización
# -------------------------
def mostrar_figura(figid):
    filas = obtener_facetas(figid)

    if not filas:
        print(f"No se encontraron facetas para figid {figid}")
        return

    plotter = pv.Plotter()
    plotter.add_axes()

    for ewkt, facetid in filas:
        geom_type, points = parse_ewkt(ewkt)

        if geom_type == "POLYGON":
            faces = [len(points)] + list(range(len(points)))
            mesh = pv.PolyData(points, faces)
            plotter.add_mesh(mesh, color="red", opacity=0.5)
        elif geom_type == "LINESTRING":
            if np.all(points[0] == points[-1]):
                points = points[:-1]
            plotter.add_lines(points, color="blue", width=2)
        elif geom_type == "POINT":
            plotter.add_points(points, color="green", point_size=10)

    plotter.show_bounds(grid='front', location='outer', all_edges=True)
    plotter.show(title=f"Figura {figid}")


# -------------------------
# Ejecución
# -------------------------
if __name__ == "__main__":
    figid = int(input("Introduce el figid a visualizar: "))
    mostrar_figura(figid)
