VISOR 3D – TFG
=================================

Descripción general
-------------------
Este proyecto implementa un visor 3D interactivo para visualizar figuras geometricas y rayos
generados mediante consultas SQL a una base de datos PostGIS. El visor permite:

- Ejecutar consultas SQL que devuelven geometrías EWKT.
- Clasificar rayos en directos, reflejados y difractados.
- Activar o desactivar cada tipo de rayo mediante filtros.
- Cambiar color y opacidad de las capas.
- Alternar entre modo rotación y modo selección.
- Seleccionar puntos en la escena mediante picking.
- Gestionar múltiples capas de visualización.

Requisitos
----------
Python:

    - Python 3.10 o superior.
Dependencias principales:

    - PyQt5
    - pyvista
    - pyvistaqt
    - numpy
    - psycopg2
Base de datos:

    - PostgreSQL con extensión PostGIS.
    - Acceso a la base de datos donde se encuentran las geometrías EWKT.

Instalación
-----------
1. Clonar el repositorio

2. Instalar dependencias:

    pip install -r requirements.txt

3. Configurar la conexión a la base de datos en conexionBD.py:

    DB_CONFIG = {
    "host": "host",
    "port": xxxx,
    "user": "user",
    "password": "password",
    "dbname": "name"
  }

Ejecución
---------
Para iniciar el visor:

    python main.py

Uso del visor
-------------
1. Ejecutar consultas SQL:
    - Escribir una consulta que devuelva geometrías EWKT.
    - Pulsar el botón "Ejecutar".

2. Gestión de capas:
    - Doble clic en una capa -> activar/desactivar.
    - Botón "Borrar" -> eliminar capa.
    - Botón "Color" -> cambiar color.
    - Slider -> ajustar opacidad.

3. Modos de interacción:
    - Modo rotación -> mover la cámara.
    - Modo selección -> seleccionar puntos en la escena.
    - Si un modo ya está activo, el visor muestra un aviso.

Autor
-----
Alejandro Montalban Pallan
Trabajo Fin de Grado – Universidad de Alcalá
Grado en Ingeniería de Computadores
