# parser_shapely.py
import numpy as np
from shapely.geometry import Polygon, Point, LineString, MultiPolygon, MultiLineString, MultiPoint, GeometryCollection

def parse_ewkt_shapely(ewkt):
    """
    Convierte EWKT a lista de tuplas [(tipo_geom, lista_de_puntos), ...]
    Soporta POINT, LINESTRING, POLYGON, MULTI*, TIN y POLYHEDRALSURFACE.
    """
    if not ewkt:
        return []

    # Quitar SRID si existe
    if ewkt.upper().startswith("SRID"):
        ewkt = ewkt.split(";", 1)[1].strip()

    geom_header = ewkt.split("(", 1)[0].strip().upper()
    geom_type = geom_header.split()[0]

    coords_text = ewkt[ewkt.find("(")+1 : ewkt.rfind(")")].strip()

    def parse_coords(text):
        points = []
        for pt in text.split(","):
            nums = list(map(float, pt.strip().split()))
            if len(nums) == 2:
                nums.append(0.0)
            points.append(tuple(nums))
        return points

    # -------------------------
    # POLYHEDRALSURFACE Z
    # -------------------------
    if geom_type == "POLYHEDRALSURFACE":
        faces = []
        # Extraer cada cara ((…))
        import re
        raw_faces = re.findall(r"\(\(([^()]+)\)\)", coords_text)
        for face_text in raw_faces:
            pts = parse_coords(face_text)
            faces.append(("POLYGON", pts))
        return faces

    # -------------------------
    # POLYGON
    # -------------------------
    elif geom_type == "POLYGON":
        import re
        rings = re.findall(r"\(([^()]+)\)", coords_text)
        return [("POLYGON", parse_coords(r)) for r in rings]

    # -------------------------
    # POINT
    # -------------------------
    elif geom_type == "POINT":
        return [("POINT", parse_coords(coords_text))]

    # -------------------------
    # LINESTRING
    # -------------------------
    elif geom_type == "LINESTRING":
        return [("LINESTRING", parse_coords(coords_text))]

    # -------------------------
    # MULTIPOINT
    # -------------------------
    elif geom_type == "MULTIPOINT":
        import re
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
        import re
        lines = re.findall(r"\(([^()]+)\)", coords_text)
        return [("LINESTRING", parse_coords(line)) for line in lines]

    # -------------------------
    # MULTIPOLYGON
    # -------------------------
    elif geom_type == "MULTIPOLYGON":
        import re
        polys_raw = re.findall(r"\(\(([^()]+)\)\)", coords_text)
        return [("POLYGON", parse_coords(poly)) for poly in polys_raw]

    # -------------------------
    # TIN
    # -------------------------
    elif geom_type == "TIN":
        import re
        tris = re.findall(r"\(\(([^()]+)\)\)", coords_text)
        return [("POLYGON", parse_coords(tri)) for tri in tris]

    # -------------------------
    # GEOMETRYCOLLECTION
    # -------------------------
    elif geom_type == "GEOMETRYCOLLECTION":
        from core.parser import split_top_level
        stack = [coords_text]
        results = []
        while stack:
            geom_str = stack.pop().strip()
            if geom_str.upper().startswith("GEOMETRYCOLLECTION"):
                inner = geom_str[geom_str.find("(")+1 : geom_str.rfind(")")]
                items = split_top_level(inner)
                stack.extend(items)
            else:
                from core.parser import parse_ewkt
                results.extend(parse_ewkt(geom_str))
        return results

    else:
        raise ValueError(f"Tipo de geometría no soportado: {geom_type}")


def ewkt_a_numpy(parsed_geom):
    """
    Convierte la salida de parse_ewkt_shapely a numpy arrays
    """
    result = []
    for geom_type, pts in parsed_geom:
        arr = np.array(pts)
        result.append((geom_type, arr))
    return result