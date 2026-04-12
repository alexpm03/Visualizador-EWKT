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
- Gestionar múltiples capas de visualización.
- Eliminar capas
- click derecho sobre geometrias para ver informacion
- doble click en capa para ocultar capa
  
Requisitos
----------
Python:

    - Python 3.10 o superior.
Dependencias principales:

    - PySide6
    - pyvista6
    - pyvistaqt
    - numpy
    - psycopg2
    - shapely
Base de datos:

    - PostgreSQL con extensión PostGIS.
    - Acceso a la base de datos donde se encuentran las geometrías EWKT.

Instalación
-----------
1. Clonar el repositorio

2. Instalar dependencias:

    pip install -r requirements.txt

3. Configurar la conexión a la base de datos en `config.json`:

    {
      "database": {
        "host": "host",
        "port": 5432,
        "user": "user",
        "password": "password",
        "dbname": "name"
      }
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


Autor
-----
Alejandro Montalban Pallan
Trabajo Fin de Grado – Universidad de Alcalá
Grado en Ingeniería de Computadores
