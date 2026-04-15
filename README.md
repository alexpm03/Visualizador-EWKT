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
- Historial de consultas
- Eliminar capas
- click derecho sobre geometrias para ver informacion
- doble click en capa para ocultar capa
- configurar la longitud de conos de keller
- Manejo de la camara con distintas configuraciones como centrar o uso de distintas vistas
- ventanas auxiliares de detalles de cada capa o de los puntos representados sobre cada capa
- Heramienta de representacion de angulo y puntos sobre superficies

  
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

Uso de Modo inspeccion
-------------
En el modo inspeccion podemos seleccionar puntos con el click izq en los puntos de la figura seleccionada, estos puntos se unen automaticamente y adquieren nombres por defecto, musntrasn la sitancia en varias dimensiones de punto a punto, si volvermos a clickar sobre un punto este se eliminara automaticamnte. Una vez hayamos terminado con el modo inspeccion podremos modificar el color de puntos y lineas, añadir nuevas conexiones entre pnutos como nosotros decidamos. podemos centrar la camara en punto acceder a sus coordenadas y cambiar su nombre.

Uso de Modo angulo
-------------
En el modo angulo podemos usar las conexiones ya creadas entre puntos en el modo inspeccion para calcular el angulo entre 3 puntos, de manera que al seleccionar 3 puntos en el visor obtendremos el angulo del segundo punto (vertice) estas medidas quedan representadas en la tabla de angulos de la ventana auxiliar de detalles puntos.

Autor
-----
Alejandro Montalban Pallan
Trabajo Fin de Grado – Universidad de Alcalá
Grado en Ingeniería de Computadores
