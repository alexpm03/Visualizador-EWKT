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

# Flag para mostrar mapa de calor
mostrar_heatmap = True  # True = mostrar, False = ocultar


# -------------------------
# Llamada a tu parser EWKT (igual que antes)
# -------------------------
def parse_ewkt(ewkt):
    if ewkt.startswith("SRID"):
        ewkt = ewkt.split(";", 1)[1]
    ewkt = ewkt.strip()
    match = re.match(r"^(\w+)( Z)?\s*\((.+)\)$", ewkt, re.DOTALL)
    if not match:
        raise ValueError(f"EWKT inválido: {ewkt[:30]}")
    geom_type = match.group(1).upper()
    coords_text = match.group(3).strip()

    def parse_coords(text):
        points = []
        for pt in re.split(r"\s*,\s*", text.strip()):
            nums = list(map(float, pt.strip().split()))
            if len(nums) == 2:
                nums.append(0.0)
            points.append(tuple(nums))
        return points

    if geom_type == "POINT":
        return [("POINT", parse_coords(coords_text))]
    elif geom_type == "LINESTRING":
        return [("LINESTRING", parse_coords(coords_text))]
    elif geom_type == "POLYGON":
        rings = re.findall(r"\(([^()]+)\)", coords_text)
        return [("POLYGON", parse_coords(ring)) for ring in rings]
    elif geom_type == "MULTIPOINT":
        if coords_text.startswith("("):
            pts = re.findall(r"\(([^()]+)\)", coords_text)
            points = []
            for p in pts:
                points.extend(parse_coords(p))
        else:
            points = parse_coords(coords_text)
        return [("MULTIPOINT", points)]

    elif geom_type == "MULTILINESTRING":
        lines = re.findall(r"\(([^()]+)\)", coords_text)
        return [("LINESTRING", parse_coords(line)) for line in lines]
    elif geom_type == "MULTIPOLYGON":
        polys_raw = re.findall(r"\(\(([^()]+)\)\)", coords_text)
        return [("POLYGON", parse_coords(poly)) for poly in polys_raw]
    elif geom_type == "GEOMETRYCOLLECTION":
        inner_geoms = []
        depth = 0
        start = 0
        for i, c in enumerate(coords_text):
            if c == "(":
                depth += 1
            elif c == ")":
                depth -= 1
            elif c == "," and depth == 0:
                inner_geoms.append(coords_text[start:i].strip())
                start = i + 1
        inner_geoms.append(coords_text[start:].strip())
        results = []
        for g in inner_geoms:
            results.extend(parse_ewkt(g))
        return results
    else:
        raise ValueError(f"Tipo de geometría no soportado: {geom_type}")



# -------------------------
# Elegir modo
# -------------------------
modo = input("Modo (1=rango facetas, 2=superficie completa): ")

# Obtenemos el rango real de facetid
cur.execute("SELECT MIN(facetid), MAX(facetid) FROM facets;")
min_id, max_id = cur.fetchone()

if modo == "1":
    start_id = int(input(f"FacetID inicial (>= {min_id}): "))
    end_id   = int(input(f"FacetID final (<= {max_id}): "))

    # Limitar a los valores válidos
    start_id = max(start_id, min_id)
    end_id   = min(end_id, max_id)

    cur.execute(
        """
        SELECT ST_AsEWKT(geom)
        FROM facets
        WHERE facetid BETWEEN %s AND %s
        ORDER BY facetid;
        """,
        (start_id, end_id)
    )
    filas = cur.fetchall()

elif modo == "2":
    cur.execute(
        """
        SELECT ST_AsEWKT(
            ST_BuildArea(ST_Union(geom))
        )
        FROM facets;
        """
    )
    filas = [cur.fetchone()]  # lista para reutilizar el bucle

else:
    print("Modo no válido")
    conn.close()
    exit()

# -------------------------
# Cargar mapa de impactos
# -------------------------
cur.execute("""
    SELECT
        floor(ST_X(pt)*20)/20 AS x,
        floor(ST_Y(pt)*20)/20 AS y,
        COUNT(*) AS impactos
    FROM rayos
    WHERE pt IS NOT NULL
    GROUP BY x,y;
""")

heat_data = cur.fetchall()

# -------------------------
# Preparar mapa de calor
# -------------------------
heat_points = []
heat_values = []

for x, y, count in heat_data:

    heat_points.append([x, y, 0])
    heat_values.append(count)

heat_points = np.array(heat_points)
heat_values = np.array(heat_values)


# -------------------------
# Visualización con PyVista
# -------------------------
plotter = pv.Plotter()

for (geom_ewkt,) in filas:
    # parsear EWKT para obtener geoms
    geoms = parse_ewkt(geom_ewkt)
    for geom_type, points in geoms:
        if not points:
            continue
        points_np = np.array(points)

        if geom_type == "POLYGON":
            faces = [len(points_np)] + list(range(len(points_np)))
            mesh = pv.PolyData(points_np, faces)
            plotter.add_mesh(mesh, color='red', opacity=0.5)


        elif geom_type == "LINESTRING":
            # eliminar último punto si es igual al primero para evitar error
            if np.all(points_np[0] == points_np[-1]):
                points_np = points_np[:-1]
            plotter.add_lines(points_np, color='blue', width=2)


# -------------------------
# Dibujar mapa de calor
# -------------------------
if mostrar_heatmap and len(heat_points) > 0:

    heat_cloud = pv.PolyData(heat_points)
    heat_cloud["impactos"] = heat_values

    plotter.add_mesh(
        heat_cloud,
        scalars="impactos",
        point_size=12,
        render_points_as_spheres=True,
        cmap="hot"
    )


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