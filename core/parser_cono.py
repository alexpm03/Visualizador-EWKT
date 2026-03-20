# parser_cono.py

import numpy as np
from shapely import wkb


def parsear_conos_keller_debug(texto):
    """
    Convierte el TEXT de la columna keller a:
    vertex, axis, theta

    Entrada ejemplo:
    (geom_wkb,f,vertex_wkb,unit_wkb,theta)
    """

    if texto is None:
        raise ValueError("El campo keller es NULL")

    if not isinstance(texto, str):
        texto = str(texto)

    texto = texto.strip()

    # quitar paréntesis exteriores
    if texto.startswith("(") and texto.endswith(")"):
        texto = texto[1:-1]

    partes = texto.split(",")

    if len(partes) < 5:
        raise ValueError(
            f"Formato incorrecto del cono Keller. Esperaba 5 campos y recibí {len(partes)}.\n"
            f"Contenido:\n{texto[:200]}"
        )

    try:
        geom_hex = partes[0]
        oriented = partes[1]
        vertex_hex = partes[2]
        unit_hex = partes[3]
        theta_txt = partes[4]

        # limpiar espacios
        vertex_hex = vertex_hex.strip()
        unit_hex = unit_hex.strip()
        theta_txt = theta_txt.strip()

        # convertir WKB
        vertex_geom = wkb.loads(bytes.fromhex(vertex_hex))
        unit_geom = wkb.loads(bytes.fromhex(unit_hex))

        vertex = np.array([vertex_geom.x, vertex_geom.y, vertex_geom.z])
        axis = np.array([unit_geom.x, unit_geom.y, unit_geom.z])
        # Normalizar
        norm = np.linalg.norm(axis)
        if norm == 0:
            raise ValueError("Axis vector nulo")
        axis = axis / norm

        # Forzar dirección consistente (MUY IMPORTANTE)
        if axis[0] < 0:
            axis = -axis
        theta = float(theta_txt)

        return vertex, axis, theta

    except Exception as e:
        raise ValueError(
            f"Error parseando cono Keller.\n"
            f"Datos:\n{texto[:200]}\n\n"
            f"Error original: {e}"
        )