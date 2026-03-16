import pyvista as pv
import numpy as np


def crear_cono_keller(vertex, direction, theta, height=10):

    cone = pv.Cone(
        center=vertex,
        direction=direction,
        height=height,
        angle=np.degrees(theta),
        resolution=50
    )

    return cone