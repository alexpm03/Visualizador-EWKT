import json
from pathlib import Path

import psycopg2

DEFAULT_DB_CONFIG = {
    "host": "localhost",
    "port": 5432,
    "user": "postgres",
    "password": "clave",
    "dbname": "tfg_real"
}
CONFIG_PATH = Path(__file__).resolve().parents[1] / "config.json"


def cargar_db_config():
    """
    Carga la configuración de conexión desde config.json.
    Si no existe o es inválido, usa valores por defecto.
    """
    if not CONFIG_PATH.exists():
        return dict(DEFAULT_DB_CONFIG)

    try:
        with CONFIG_PATH.open("r", encoding="utf-8") as archivo:
            data = json.load(archivo)
    except (OSError, json.JSONDecodeError):
        return dict(DEFAULT_DB_CONFIG)

    db_config = data.get("database", {})
    if not isinstance(db_config, dict):
        return dict(DEFAULT_DB_CONFIG)

    config = dict(DEFAULT_DB_CONFIG)
    config.update({k: v for k, v in db_config.items() if v not in (None, "")})
    return config


# -------------------------
# Función para conectarse
# -------------------------
def conectar_bd():
    """
    Devuelve una conexión activa a la base de datos.
    """
    try:
        conn = psycopg2.connect(**cargar_db_config())
        return conn
    except Exception as e:
        raise ConnectionError(f"No se pudo conectar a la BD: {e}")


# -------------------------
# Función para obtener todos los figid
# -------------------------
def obtener_figids(conn):
    """
    Devuelve una lista de todos los figid existentes.
    """
    with conn.cursor() as cur:
        cur.execute("SELECT DISTINCT figid FROM facets ORDER BY figid;")
        rows = cur.fetchall()
    return [r[0] for r in rows]


# -------------------------
# Función para obtener facetids de un figid
# -------------------------
def obtener_facetids_por_figid(conn, figid):
    """
    Devuelve una lista de facetid que pertenecen a un figid dado.
    """
    with conn.cursor() as cur:
        cur.execute(
            "SELECT facetid FROM facets WHERE figid=%s ORDER BY facetid;",
            (figid,)
        )
        rows = cur.fetchall()
    return [r[0] for r in rows]


# -------------------------
# Función para obtener geometrías EWKT de facetids
# -------------------------
def obtener_ewkt_facetas(conn, facetids):
    """
    Devuelve una lista de EWKT de las facetas indicadas en facetids.
    """
    if not facetids:
        return []

    placeholder = ",".join(["%s"] * len(facetids))
    query = f"SELECT ST_AsEWKT(geom) FROM facets WHERE facetid IN ({placeholder}) ORDER BY facetid;"
    with conn.cursor() as cur:
        cur.execute(query, tuple(facetids))
        rows = cur.fetchall()
    return [r[0] for r in rows]



def obtener_rayos(conn):
    cur = conn.cursor()
    cur.execute("""
        SELECT ST_AsEWKT(ray)
        FROM rayos
        WHERE ray IS NOT NULL;
    """)
    return cur.fetchall()



# -------------------------
# Función para cerrar la conexión
# -------------------------
def cerrar_bd(conn):
    if conn:
        conn.close()
