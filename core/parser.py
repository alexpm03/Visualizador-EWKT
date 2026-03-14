# parser.py
import re
import numpy as np

# -------------------------
# Parser EWKT
# -------------------------
import re

def parse_ewkt(ewkt):
    """
    Convierte una geometría EWKT en una lista de tuplas:
    [(tipo_geom, lista_de_puntos), ...]

    tipo_geom: 'POINT', 'LINESTRING', 'POLYGON', etc.
    lista_de_puntos: [(x,y,z), ...]
    """

    if not ewkt:
        return []

    # -------------------------
    # Quitar SRID si existe
    # -------------------------
    if ewkt.upper().startswith("SRID"):
        ewkt = ewkt.split(";", 1)[1]

    ewkt = ewkt.strip()

    # -------------------------
    # Extraer tipo de geometría
    # -------------------------
    geom_header = ewkt.split("(", 1)[0].strip().upper()

    # Eliminar dimensiones Z/M/ZM
    geom_type = geom_header.split()[0]

    # Contenido interior
    coords_text = ewkt[ewkt.find("(") + 1 : ewkt.rfind(")")].strip()

    # -------------------------
    # Parsear coordenadas
    # -------------------------
    def parse_coords(text):
        points = []
        for pt in re.split(r"\s*,\s*", text.strip()):
            nums = list(map(float, pt.strip().split()))
            if len(nums) == 2:
                nums.append(0.0)
            points.append(tuple(nums))
        return points

    # -------------------------
    # POINT
    # -------------------------
    if geom_type == "POINT":
        return [("POINT", parse_coords(coords_text))]

    # -------------------------
    # LINESTRING
    # -------------------------
    elif geom_type == "LINESTRING":
        puntos = parse_coords(coords_text)
        return [("LINESTRING", puntos)]

    # -------------------------
    # POLYGON
    # -------------------------
    elif geom_type == "POLYGON":
        rings = re.findall(r"\(([^()]+)\)", coords_text)
        return [("POLYGON", parse_coords(ring)) for ring in rings]

    # -------------------------
    # MULTIPOINT
    # -------------------------
    elif geom_type == "MULTIPOINT":
        if coords_text.startswith("("):
            pts = re.findall(r"\(([^()]+)\)", coords_text)
            points = []
            for p in pts:
                points.extend(parse_coords(p))
        else:
            points = parse_coords(coords_text)
        return [("MULTIPOINT", points)]

    # -------------------------
    # MULTILINESTRING
    # -------------------------
    elif geom_type == "MULTILINESTRING":
        lines = re.findall(r"\(([^()]+)\)", coords_text)
        return [("LINESTRING", parse_coords(line)) for line in lines]

    # -------------------------
    # MULTIPOLYGON
    # -------------------------
    elif geom_type == "MULTIPOLYGON":
        polys_raw = re.findall(r"\(\(([^()]+)\)\)", coords_text)
        return [("POLYGON", parse_coords(poly)) for poly in polys_raw]

    # -------------------------
    # POLYHEDRALSURFACE
    # -------------------------
    elif geom_type == "POLYHEDRALSURFACE":
        faces = re.findall(r"\(\(([^()]+)\)\)", coords_text)
        return [("POLYGON", parse_coords(face)) for face in faces]

    # -------------------------
    # TIN (Triangulated surface)
    # -------------------------
    elif geom_type == "TIN":
        triangles = re.findall(r"\(\(([^()]+)\)\)", coords_text)
        return [("POLYGON", parse_coords(tri)) for tri in triangles]

    # -------------------------
    # GEOMETRYCOLLECTION
    # -------------------------
    elif geom_type == "GEOMETRYCOLLECTION":
        # Usamos un stack en lugar de recursión
        stack = [coords_text]
        results = []

        while stack:
            geom_str = stack.pop().strip()
            # Si dentro hay otra GEOMETRYCOLLECTION, separamos los elementos de nivel superior
            if geom_str.upper().startswith("GEOMETRYCOLLECTION"):
                inner = geom_str[geom_str.find("(")+1 : geom_str.rfind(")")]
                # split_top_level separa por comas pero solo a nivel top-level
                items = split_top_level(inner)
                stack.extend(items)
            else:
                # Para geometrías simples (POLYGON, POINT, etc.) llamamos al parser normal
                results.extend(parse_ewkt(geom_str))
        return results

    else:
        raise ValueError(f"Tipo de geometría no soportado: {geom_type}")


# -------------------------
# Función auxiliar: convertir a numpy
# -------------------------
def ewkt_a_numpy(parsed_geom):
    """
    Convierte la salida de parse_ewkt a una lista de arrays de numpy.
    Cada elemento es (tipo_geom, array_de_puntos)
    """
    result = []
    for geom_type, points in parsed_geom:
        arr = np.array(points)
        result.append((geom_type, arr))
    return result

def split_top_level(text):
    """
    Devuelve una lista de strings separadas por comas, 
    pero solo a nivel top-level (sin separar coordenadas internas).
    """
    result = []
    depth = 0
    start = 0
    for i, c in enumerate(text):
        if c == '(':
            depth += 1
        elif c == ')':
            depth -= 1
        elif c == ',' and depth == 0:
            result.append(text[start:i].strip())
            start = i + 1
    result.append(text[start:].strip())
    return result

def parse_geometrycollection(coords_text):
    """
    Procesa GEOMETRYCOLLECTION de forma iterativa.
    Devuelve lista de (tipo, puntos).
    """
    stack = [coords_text]
    results = []

    while stack:
        geom_str = stack.pop()
        geom_str = geom_str.strip()
        if geom_str.upper().startswith("GEOMETRYCOLLECTION"):
            inner = geom_str[geom_str.find("(")+1 : geom_str.rfind(")")]
            items = split_top_level(inner)
            stack.extend(items)
        else:
            results.extend(parse_ewkt(geom_str))  # Aquí parse_ewkt normal para tipos simples
    return results