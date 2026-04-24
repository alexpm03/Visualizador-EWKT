"""

Pequeñas utilidades de parseo compartidas entre módulos.

La lógica activa de parseo EWKT usada por la aplicación está en
`core/parser_shapely.py`.

Este módulo se mantiene intencionalmente mínimo para evitar duplicar lógica.

"""

def dividir_nivel_superior(texto: str) -> list[str]:
    """
    Divide el contenido interno de una GEOMETRYCOLLECTION por comas,
    pero solo en el nivel superior (sin romper paréntesis internos).

    Ejemplo:
      "POINT(...),LINESTRING(...),GEOMETRYCOLLECTION(...)" ->
      ["POINT(...)", "LINESTRING(...)", ...]
    """

    resultados: list[str] = []
    profundidad = 0
    inicio = 0

    for i, c in enumerate(texto):
        if c == "(":
            profundidad += 1
        elif c == ")":
            profundidad -= 1
        elif c == "," and profundidad == 0:
            resultados.append(texto[inicio:i].strip())
            inicio = i + 1

    resultados.append(texto[inicio:].strip())
    return resultados