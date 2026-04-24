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
# Función para cerrar la conexión
# -------------------------
def cerrar_bd(conn):
    if conn:
        conn.close()
