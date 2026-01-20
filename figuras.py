import pyvista as pv

ewkt = "SRID=4326;POINT ZM (1.0 2.0 3.0 4.0)"

# PyVista no tiene ningún método para leer EWKT
mesh = pv.read(ewkt)
