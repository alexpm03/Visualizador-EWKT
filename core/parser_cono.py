# parser_cono.py

import numpy as np
from shapely import wkb


def parsear_conos_keller_debug(texto):
    """
    Convierte el TEXT de la columna keller a:
    vértice, eje, ángulo (theta)

    Entrada ejemplo:
    (geom_wkb,f,vertex_wkb,unit_wkb,theta)
    """

    if texto is None:
        raise ValueError("El campo keller es NULL")

    if not isinstance(texto, str):
        texto = str(texto)

    texto = texto.strip()

    # Quitar paréntesis exteriores
    if texto.startswith("(") and texto.endswith(")"):
        texto = texto[1:-1]

    partes = texto.split(",")

    if len(partes) < 5:
        raise ValueError(
            f"Formato incorrecto del cono Keller. Se esperaban 5 campos y se recibieron {len(partes)}.\n"
            f"Contenido:\n{texto[:200]}"
        )

    try:
        geom_hex = partes[0]
        orientado = partes[1]
        vertice_hex = partes[2]
        eje_hex = partes[3]
        theta_txt = partes[4]

        # Limpiar espacios
        vertice_hex = vertice_hex.strip()
        eje_hex = eje_hex.strip()
        theta_txt = theta_txt.strip()

        # Convertir WKB
        vertice_geom = wkb.loads(bytes.fromhex(vertice_hex))
        eje_geom = wkb.loads(bytes.fromhex(eje_hex))

        vertice = np.array([vertice_geom.x, vertice_geom.y, vertice_geom.z])
        eje = np.array([eje_geom.x, eje_geom.y, eje_geom.z])

        # Normalizar eje
        norma = np.linalg.norm(eje)
        if norma == 0:
            raise ValueError("El vector eje es nulo")

        eje = eje / norma

        # Forzar dirección consistente (importante para coherencia)
        if eje[0] < 0:
            eje = -eje

        theta = float(theta_txt)

        return vertice, eje, theta

    except Exception as e:
        raise ValueError(
            f"Error al parsear cono Keller.\n"
            f"Datos:\n{texto[:200]}\n\n"
            f"Error original: {e}"
        )