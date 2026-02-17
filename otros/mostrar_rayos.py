import re
import psycopg2
import pyvista as pv
import numpy as np

# -------------------------
# Conexión a la base de datos
# -------------------------
conn = psycopg2.connect(
    host="localhost",
    port=5432,
    user="postgres",
    password="clave",
    dbname="tfg_real"
)
cur = conn.cursor()

# -------------------------
# Parser EWKT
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

    def parse_coords(text):
        pts = []
        for p in text.split(","):
            nums = list(map(float, p.strip().split()))
            if len(nums) == 2:
                nums.append(0.0)
            pts.append(nums)
        return pts

    if geom_type == "POLYGON":
        ring = re.findall(r"\(([^()]+)\)", coords_text)[0]
        return [("POLYGON", parse_coords(ring))]

    elif geom_type == "LINESTRING":
        return [("LINESTRING", parse_coords(coords_text))]

    return []

# -------------------------
# Elegir modo de superficie
# -------------------------
modo = input("Modo (1=rango facetas, 2=superficie completa): ")

if modo == "1":
    cur.execute("SELECT MIN(facetid), MAX(facetid) FROM facets;")
    min_id, max_id = cur.fetchone()

    start_id = int(input(f"FacetID inicial (>= {min_id}): "))
    end_id   = int(input(f"FacetID final (<= {max_id}): "))

    cur.execute("""
        SELECT ST_AsEWKT(geom)
        FROM facets
        WHERE facetid BETWEEN %s AND %s
        ORDER BY facetid;
    """, (start_id, end_id))

    filas = cur.fetchall()

elif modo == "2":
    cur.execute("""
        SELECT ST_AsEWKT(
            ST_BuildArea(ST_Union(geom))
        )
        FROM facets;
    """)
    filas = [cur.fetchone()]

else:
    print("Modo no válido")
    conn.close()
    exit()

# -------------------------
# Cargar TODOS los rayos
# -------------------------
cur.execute("""
    SELECT ST_AsEWKT(ray)
    FROM rayos
    WHERE ray IS NOT NULL;
""")

rayos = cur.fetchall()

# -------------------------
# Visualización
# -------------------------
plotter = pv.Plotter()

# ---- Dibujar superficie ----
for (geom_ewkt,) in filas:
    geoms = parse_ewkt(geom_ewkt)
    for geom_type, points in geoms:
        pts = np.array(points)
        faces = [len(pts)] + list(range(len(pts)))
        mesh = pv.PolyData(pts, faces)
        plotter.add_mesh(mesh, color="lightgrey", opacity=0.7)

# ---- Dibujar TODOS los rayos ----
ray_points = []
ray_lines = []
idx = 0

for (ray_ewkt,) in rayos:
    geoms = parse_ewkt(ray_ewkt)
    for _, pts in geoms:
        if len(pts) < 2:
            continue
        ray_points.extend(pts)
        ray_lines.extend([2, idx, idx + 1])
        idx += 2

if ray_points:
    ray_points = np.array(ray_points)
    rays_mesh = pv.PolyData(ray_points)
    rays_mesh.lines = np.array(ray_lines)
    plotter.add_mesh(rays_mesh, color="blue", line_width=1)

# ---- Ejes y límites ----
plotter.show_bounds(
    grid='front',
    location='outer',
    all_edges=True,
    xtitle='X',
    ytitle='Y',
    ztitle='Z'
)

plotter.show()
conn.close()
