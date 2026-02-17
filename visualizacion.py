# visualizacion.py
import pyvista as pv
import numpy as np
from parser import parse_ewkt, ewkt_a_numpy

def mostrar_figura_optimizada(plotter, ewkts):

    import pyvista as pv
    from parser import parse_ewkt, ewkt_a_numpy

    meshes = []

    for ewkt in ewkts:
        parsed = parse_ewkt(ewkt)
        parsed_np = ewkt_a_numpy(parsed)

        for geom_type, points in parsed_np:
            if geom_type != "POLYGON":
                continue

            if len(points) < 3:
                continue

            faces = [len(points)] + list(range(len(points)))
            mesh = pv.PolyData(points, faces)
            meshes.append(mesh)

    if not meshes:
        return

    #  AQUÍ ESTÁ EL CAMBIO IMPORTANTE
    figura = pv.merge(meshes)
    figura.clean(inplace=True)

    plotter.clear()
    plotter.add_mesh(figura, color="red", opacity=0.6)
    plotter.render()


def mostrar_facetas_y_rayos(filas_geom, rayos=None, mostrar_heatmap=True):
    """
    Visualiza las facetas y opcionalmente los rayos.

    filas_geom: lista de EWKT de facetas (str)
    rayos: lista de tuplas (x, y, z, impacto) o None
    mostrar_heatmap: si True, dibuja los rayos como mapa de calor
    """
    from parser import parse_ewkt, ewkt_a_numpy

    # -------------------------
    # Preparar plotter
    # -------------------------
    plotter = pv.Plotter()

    # -------------------------
    # Dibujar facetas
    # -------------------------
    for ewkt in filas_geom:
        parsed = parse_ewkt(ewkt)
        parsed_np = ewkt_a_numpy(parsed)

        for geom_type, points in parsed_np:
            if geom_type == "POLYGON":
                faces = [len(points)] + list(range(len(points)))
                mesh = pv.PolyData(points, faces)
                plotter.add_mesh(mesh, color='red', opacity=0.5)

            elif geom_type == "LINESTRING":
                if np.all(points[0] == points[-1]):
                    points = points[:-1]
                plotter.add_lines(points, color='blue', width=2)

            elif geom_type == "POINT":
                plotter.add_points(points, color='green', point_size=10)

    # -------------------------
    # Dibujar rayos
    # -------------------------
    if rayos is not None and len(rayos) > 0:
        rayos = np.array(rayos)

        if mostrar_heatmap:
            # Usar mapa de calor basado en impacto
            cloud = pv.PolyData(rayos[:, :3])
            cloud["impactos"] = rayos[:, 3]
            plotter.add_mesh(
                cloud,
                scalars="impactos",
                point_size=12,
                render_points_as_spheres=True,
                cmap="hot"
            )
        else:
            # Dibujar rayos como líneas desde origen hacia punto de impacto
            for r in rayos:
                origen = np.array([r[0], r[1], 0])
                destino = np.array([r[0], r[1], r[2]])
                plotter.add_lines(np.array([origen, destino]), color="yellow", width=1)

    # -------------------------
    # Mostrar ejes y rejilla
    # -------------------------
    plotter.show_bounds(grid='front', location='outer', all_edges=True,
                        xtitle='X', ytitle='Y', ztitle='Z')

    
    
    
    # -------------------------
    # Mostrar ventana
    # -------------------------
    plotter.show()


def mostrar_facetas_y_rayos_en_plotter(self, filas_geom, rayos, mostrar_heatmap=True):
    # Borrar rayos anteriores si existieran
    if hasattr(self, 'ray_actors') and self.ray_actors:
        for actor in self.ray_actors:
            actor.SetVisibility(False)

    self.ray_actors = []

    # -------------------------
    # Dibujar facetas
    # -------------------------
    for ewkt in filas_geom:
        geoms = parse_ewkt(ewkt)
        for geom_type, points in geoms:
            if not points:
                continue
            points_np = np.array(points)

            if geom_type == "POLYGON":
                faces = [len(points_np)] + list(range(len(points_np)))
                mesh = pv.PolyData(points_np, faces)
                actor = self.plotter_widget.add_mesh(mesh, color='red', opacity=0.5)
                self.ray_actors.append(actor)

            elif geom_type == "LINESTRING":
                if np.all(points_np[0] == points_np[-1]):
                    points_np = points_np[:-1]
                actor = self.plotter_widget.add_lines(points_np, color='blue', width=2)
                self.ray_actors.append(actor)

    # -------------------------
    # Dibujar rayos / mapa de calor
    # -------------------------
    if rayos is not None and len(rayos) > 0:
        rayos_np = np.array(rayos)
        if mostrar_heatmap:
            cloud = pv.PolyData(rayos_np[:, :3])
            cloud["impactos"] = rayos_np[:, 3]
            actor = self.plotter_widget.add_mesh(
                cloud,
                scalars="impactos",
                point_size=12,
                render_points_as_spheres=True,
                cmap="hot"
            )
            self.ray_actors.append(actor)
        else:
            for r in rayos_np:
                origen = np.array([r[0], r[1], 0])
                destino = np.array([r[0], r[1], r[2]])
                actor = self.plotter_widget.add_lines(np.array([origen, destino]), color="yellow", width=1)
                self.ray_actors.append(actor)

    # -------------------------
    # Renderizar
    # -------------------------
    self.plotter_widget.render()
