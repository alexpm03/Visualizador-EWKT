# parser.py
import re
import numpy as np

# -------------------------
# Parser EWKT
# -------------------------
def parse_ewkt(ewkt):
    """
    Convierte una geometría EWKT en una lista de tuplas:
    [(tipo_geom, lista_de_puntos), ...]
    
    tipo_geom: 'POINT', 'LINESTRING', 'POLYGON', etc.
    lista_de_puntos: lista de coordenadas [(x,y,z), ...]
    """
    if not ewkt:
        return []

    # Quitar SRID si existe
    if ewkt.startswith("SRID"):
        ewkt = ewkt.split(";", 1)[1]

    ewkt = ewkt.strip()

    # ------------------------- 
    # # EXTRAER TIPO Y CONTENIDO SIN REGEX FRÁGILES 
    # # ------------------------- # 
    # Tipo de geometría (POINT, LINESTRING, POLYGON...) 
    geom_type = ewkt.split("(", 1)[0].strip().upper() 
    # Contenido entre el primer "(" y el último ")" 
    coords_text = ewkt[ewkt.find("(") + 1 : ewkt.rfind(")")].strip()

    def parse_coords(text):
        points = []
        for pt in re.split(r"\s*,\s*", text.strip()):
            nums = list(map(float, pt.strip().split()))
            if len(nums) == 2:
                nums.append(0.0)
            points.append(tuple(nums))
        return points

    # -------------------------
    # Diferentes tipos de geometría
    # -------------------------
    if geom_type == "POINT":
        return [("POINT", parse_coords(coords_text))]

    elif geom_type == "LINESTRING":
        puntos = parse_coords(coords_text)
        return [("LINESTRING", puntos)]


    elif geom_type == "POLYGON":
        # Los anillos del polígono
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
        # Recursivo para geometrías internas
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
