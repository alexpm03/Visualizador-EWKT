import psycopg2
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
import re

# -------------------------
# Conexión a la base de datos
# -------------------------
conn = psycopg2.connect(
    host="localhost",
    port=5432,
    user="postgres",
    password="clave",
    dbname="tfg_rt"
)
cur = conn.cursor()

# -------------------------
# Función para parsear cualquier EWKT (2D o 3D)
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
        # MULTIPOINT ((x y z),(x y z))  o  MULTIPOINT (x y z, x y z)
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
# Elegir figura por ID
# -------------------------
id_figura = int(input("Introduce el ID de la figura: "))

cur.execute("SELECT ST_AsEWKT(geom) FROM figuras WHERE id = %s;", (id_figura,))
result = cur.fetchone()
if not result:
    print(f"No se encontró ninguna figura con ID={id_figura}")
    conn.close()
    exit()

geom_ewkt = result[0]
geoms = parse_ewkt(geom_ewkt)

# -------------------------
# Visualización 3D
# -------------------------
fig = plt.figure()
ax = fig.add_subplot(projection='3d')

for geom_type, points in geoms:
    if not points:
        print(f"Geometría {geom_type} sin puntos, se omite")
        continue

    x, y, z = zip(*points)
    if geom_type in ["POINT", "MULTIPOINT"]:
        ax.scatter(x, y, z, marker='o', s=40, label=geom_type)
    elif geom_type == "LINESTRING":
        ax.plot(x, y, z, label=geom_type)
    elif geom_type == "POLYGON":
        ax.plot(x, y, z, c='red', linewidth=2, label="POLYGON")


ax.set_xlabel("X")
ax.set_ylabel("Y")
ax.set_zlabel("Z")
plt.title(f"Figura ID={id_figura}")
plt.legend()
plt.show()

conn.close()
