# parser_shapely.py
from core.parser import dividir_nivel_superior

def parse_ewkt_shapely(ewkt):
    """
    Convierte EWKT a lista de tuplas [(tipo_geometría, lista_de_puntos), ...]

    Soporta:
    POINT, LINESTRING, POLYGON, MULTI*, TIN, POLYHEDRALSURFACE,
    GEOMETRYCOLLECTION
    """

    if ewkt is None:
        return []

    # Soportar geometrías en binario (WKB/EWKB) devueltas por psycopg2/PostGIS,
    # para permitir consultas como: SELECT geom FROM tabla;
    if isinstance(ewkt, (bytes, bytearray, memoryview)):
        from shapely import wkb

        try:
            geom = wkb.loads(bytes(ewkt))
        except Exception:
            # A veces llega como hex en texto dentro de bytes
            try:
                geom = wkb.loads(bytes(ewkt), hex=True)
            except Exception as exc:
                # Fallback para EWKB con SRID (PostGIS) que GEOS/Shapely no siempre soporta:
                # quitamos el SRID y limpiamos el flag correspondiente.
                raw = bytes(ewkt)
                try:
                    raw_no_srid = _ewkb_drop_srid(raw)
                    geom = wkb.loads(raw_no_srid)
                except Exception as exc2:
                    raise ValueError(f"Geometría binaria no soportada: {exc2}") from exc

        ewkt = geom.wkt

    if not ewkt:
        return []

    if not isinstance(ewkt, str):
        raise TypeError(f"EWKT debe ser str/bytes, recibido: {type(ewkt).__name__}")

    # Soportar geometrías como HEX WKB/EWKB en texto (típico si la consulta devuelve
    # encode(geom, 'hex') o si el driver devuelve representación hex).
    # Ejemplo: "0103000080..."
    texto = ewkt.strip()
    if "(" not in texto:
        # Heurística: hex puro y longitud par (bytes)
        is_hex = bool(texto) and (len(texto) % 2 == 0)
        if is_hex:
            for ch in texto:
                if ch not in "0123456789abcdefABCDEF":
                    is_hex = False
                    break
        if is_hex:
            from shapely import wkb

            try:
                geom = wkb.loads(texto, hex=True)
                ewkt = geom.wkt
            except Exception:
                # Fallback EWKB con SRID
                raw = bytes.fromhex(texto)
                raw_no_srid = _ewkb_drop_srid(raw)
                geom = wkb.loads(raw_no_srid)
                ewkt = geom.wkt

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


def _ewkb_drop_srid(raw: bytes) -> bytes:
    """
    El EWKB de PostGIS puede incluir SRID (flag 0x20000000) tras el type.
    Esta función elimina ese SRID y limpia el flag para obtener WKB estándar.
    """
    if not raw or len(raw) < 9:
        return raw

    endian_flag = raw[0]
    if endian_flag == 1:
        byteorder = "little"
    elif endian_flag == 0:
        byteorder = "big"
    else:
        return raw

    type_int = int.from_bytes(raw[1:5], byteorder=byteorder, signed=False)
    if not (type_int & 0x20000000):
        return raw

    cleaned_type = type_int & ~0x20000000
    type_bytes = cleaned_type.to_bytes(4, byteorder=byteorder, signed=False)
    return raw[:1] + type_bytes + raw[9:]
