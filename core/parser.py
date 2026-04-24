"""
core/parser.py

Small parsing utilities shared across modules.

The active EWKT parsing logic used by the application lives in `core/parser_shapely.py`.
This module intentionally stays tiny to avoid duplicating parsing implementations.
"""


def split_top_level(text: str) -> list[str]:
    """
    Split a GEOMETRYCOLLECTION inner text by commas, but only at top-level depth.

    Example:
      "POINT(...),LINESTRING(...),GEOMETRYCOLLECTION(...)" -> ["POINT(...)", "LINESTRING(...)", ...]
    """
    result: list[str] = []
    depth = 0
    start = 0

    for i, c in enumerate(text):
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
        elif c == "," and depth == 0:
            result.append(text[start:i].strip())
            start = i + 1

    result.append(text[start:].strip())
    return result

