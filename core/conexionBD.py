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


def cargar_config_json() -> dict:
    if not CONFIG_PATH.exists():
        return {}
    try:
        with CONFIG_PATH.open("r", encoding="utf-8") as archivo:
            data = json.load(archivo) or {}
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def guardar_config_json(data: dict):
    if not isinstance(data, dict):
        raise ValueError("config.json debe ser un objeto JSON")
    with CONFIG_PATH.open("w", encoding="utf-8") as archivo:
        json.dump(data, archivo, ensure_ascii=False, indent=2)


def listar_db_profiles() -> dict:
    dato = cargar_config_json()
    perfiles = dato.get("database_profiles", {})
    return perfiles if isinstance(perfiles, dict) else {}


def get_db_perfil_activo():
    dato = cargar_config_json()
    nombre = dato.get("database_active_profile")
    return str(nombre) if isinstance(nombre, str) and nombre.strip() else None


def set_db_perfil_activo(nombre):
    dato = cargar_config_json()
    if nombre is None or not str(nombre).strip():
        dato.pop("database_active_profile", None)
        guardar_config_json(dato)
        return

    perfiles = dato.get("database_profiles", {})
    if not isinstance(perfiles, dict) or str(nombre) not in perfiles:
        raise KeyError("El perfil indicado no existe")

    dato["database_active_profile"] = str(nombre)
    guardar_config_json(dato)


def guardar_db_profile(nombre: str, db_config: dict, include_password: bool = False):
    if not isinstance(nombre, str) or not nombre.strip():
        raise ValueError("Nombre de perfil inválido")

    dato = cargar_config_json()
    perfiles = dato.get("database_profiles", {})
    if not isinstance(perfiles, dict):
        perfiles = {}

    cfg = dict(db_config or {})
    if not include_password:
        cfg.pop("password", None)

    perfiles[str(nombre)] = cfg
    dato["database_profiles"] = perfiles

    if dato.get("database_active_profile") == str(nombre):
        dato["database"] = cfg

    guardar_config_json(dato)


def borrar_db_profile(nombre: str):
    dato = cargar_config_json()
    perfiles = dato.get("database_profiles", {})
    if not isinstance(perfiles, dict):
        return

    perfiles.pop(str(nombre), None)
    dato["database_profiles"] = perfiles
    if dato.get("database_active_profile") == str(nombre):
        dato.pop("database_active_profile", None)
    guardar_config_json(dato)

"""
    Carga la configuración de conexión desde config.json.
    Si no existe o es inválido, usa valores por defecto.
    """
def cargar_db_config():
    
    data = cargar_config_json()
    if not data:
        return dict(DEFAULT_DB_CONFIG)

    active_profile = data.get("database_active_profile")
    if isinstance(active_profile, str) and active_profile.strip():
        perfiles = data.get("database_profiles", {})
        if isinstance(perfiles, dict):
            perfil_cfg = perfiles.get(active_profile)
            if isinstance(perfil_cfg, dict):
                config = dict(DEFAULT_DB_CONFIG)
                config.update({k: v for k, v in perfil_cfg.items() if v not in (None, "")})
                return config

    db_config = data.get("database", {})
    if not isinstance(db_config, dict):
        return dict(DEFAULT_DB_CONFIG)

    config = dict(DEFAULT_DB_CONFIG)
    config.update({k: v for k, v in db_config.items() if v not in (None, "")})
    return config

"""
    Guarda la configuración de conexión en config.json (sección 'database').
    Mantiene cualquier otra clave del JSON.
    """
def guardar_db_config(db_config: dict):
    
    data = cargar_config_json()
    data["database"] = dict(db_config)
    guardar_config_json(data)


def conectar_bd_config(db_config: dict):
    
    try:
        conn = psycopg2.connect(**db_config)
        return conn
    except Exception as e:
        raise ConnectionError(f"No se pudo conectar a la BD: {e}")

"""
Funcion para conectarse 
"""
def conectar_bd():

    try:
        conn = psycopg2.connect(**cargar_db_config())
        return conn
    except Exception as e:
        raise ConnectionError(f"No se pudo conectar a la BD: {e}")



"""
funcion para cerrar conexion
"""
def cerrar_bd(conn):
    if conn:
        conn.close()
