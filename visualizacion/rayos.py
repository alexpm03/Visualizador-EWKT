import numpy as np
import pyvista as pv


def clasificar_rayo(puntos):
    """
    Clasifica un rayo según el número de puntos
    """
    if len(puntos) == 2:
        return "directo"
    elif len(puntos) == 3:
        return "reflejado"
    return "difractado"


def crear_mesh_lineas(lista_rayos):
    """
    Agrupa múltiples rayos en un único PolyData
    """
    if not lista_rayos:
        return None

    all_pts = np.vstack(lista_rayos)

    lines = []
    offset = 0
    for pts in lista_rayos:
        for i in range(len(pts) - 1):
            lines.append([2, offset + i, offset + i + 1])
        offset += len(pts)

    mesh = pv.PolyData(all_pts)
    mesh.lines = np.array(lines).flatten()
    return mesh