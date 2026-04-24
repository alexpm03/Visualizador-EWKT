# parser_shapely.py
from core.parser import dividir_nivel_superior

def parse_ewkt_shapely(ewkt):
    """
    Convierte EWKT a lista de tuplas [(tipo_geometría, lista_de_puntos), ...]

    Soporta:
    POINT, LINESTRING, POLYGON, MULTI*, TIN, POLYHEDRALSURFACE,
    GEOMETRYCOLLECTION
    """

    if not ewkt:
        return []

    # Quitar SRID si existe
    if ewkt.upper().startswith("SRID"):
        ewkt = ewkt.split(";", 1)[1].strip()

    encabezado = ewkt.split("(", 1)[0].strip().upper()
    tipo_geometria = encabezado.split()[0]

    contenido = ewkt[ewkt.find("(") + 1 : ewkt.rfind(")")].strip()

    def parsear_puntos(texto):
        puntos = []
        for punto in texto.split(","):
            numeros = list(map(float, punto.strip().split()))
            if len(numeros) == 2:
                numeros.append(0.0)
            puntos.append(tuple(numeros))
        return puntos

    # -------------------------
    # POLYHEDRALSURFACE Z
    # -------------------------
    if tipo_geometria == "POLYHEDRALSURFACE":
        import re
        caras = re.findall(r"\(\(([^()]+)\)\)", contenido)
        return [("POLYGON", parsear_puntos(cara)) for cara in caras]

    # -------------------------
    # POLYGON
    # -------------------------
    elif tipo_geometria == "POLYGON":
        import re
        anillos = re.findall(r"\(([^()]+)\)", contenido)
        return [("POLYGON", parsear_puntos(anillo)) for anillo in anillos]

    # -------------------------
    # POINT
    # -------------------------
    elif tipo_geometria == "POINT":
        return [("POINT", parsear_puntos(contenido))]

    # -------------------------
    # LINESTRING
    # -------------------------
    elif tipo_geometria == "LINESTRING":
        return [("LINESTRING", parsear_puntos(contenido))]

    # -------------------------
    # MULTIPOINT
    # -------------------------
    elif tipo_geometria == "MULTIPOINT":
        import re
        if contenido.startswith("("):
            puntos_raw = re.findall(r"\(([^()]+)\)", contenido)
            puntos = []
            for p in puntos_raw:
                puntos.extend(parsear_puntos(p))
        else:
            puntos = parsear_puntos(contenido)

        return [("MULTIPOINT", puntos)]

    # -------------------------
    # MULTILINESTRING
    # -------------------------
    elif tipo_geometria == "MULTILINESTRING":
        import re
        lineas = re.findall(r"\(([^()]+)\)", contenido)
        return [("LINESTRING", parsear_puntos(linea)) for linea in lineas]

    # -------------------------
    # MULTIPOLYGON
    # -------------------------
    elif tipo_geometria == "MULTIPOLYGON":
        import re
        poligonos = re.findall(r"\(\(([^()]+)\)\)", contenido)
        return [("POLYGON", parsear_puntos(poligono)) for poligono in poligonos]

    # -------------------------
    # TIN
    # -------------------------
    elif tipo_geometria == "TIN":
        import re
        triangulos = re.findall(r"\(\(([^()]+)\)\)", contenido)
        return [("POLYGON", parsear_puntos(triangulo)) for triangulo in triangulos]

    # -------------------------
    # GEOMETRYCOLLECTION
    # -------------------------
    elif tipo_geometria == "GEOMETRYCOLLECTION":
        pila = [contenido]
        resultados = []

        while pila:
            elemento = pila.pop().strip()

            if elemento.upper().startswith("GEOMETRYCOLLECTION"):
                interno = elemento[elemento.find("(")+1 : elemento.rfind(")")]
                items = dividir_nivel_superior(interno)
                pila.extend(items)
            else:
                resultados.extend(parse_ewkt_shapely(elemento))

        return resultados

    else:
        raise ValueError(f"Tipo de geometría no soportado: {tipo_geometria}")