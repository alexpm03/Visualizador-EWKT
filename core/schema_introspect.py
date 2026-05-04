from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ColumnInfo:
    nombre: str
    tipo: str
    nullable: bool
    is_pk: bool = False
    fk_ref: str | None = None

    # Compat: nombres antiguos/alternativos usados por otras vistas (db_dialogs, etc.)
    @property
    def name(self) -> str:  # pragma: no cover
        return self.nombre

    @property
    def data_type(self) -> str:  # pragma: no cover
        return self.tipo

    @property
    def is_nullable(self) -> bool:  # pragma: no cover
        return self.nullable


def listar_schemas(conn) -> list[str]:
    with conn.cursor() as cursor:
        cursor.execute(
            """
            SELECT schema_name
            FROM information_schema.schemata
            WHERE schema_name NOT IN ('pg_catalog', 'information_schema')
            ORDER BY schema_name
            """
        )
        return [row[0] for row in cursor.fetchall()]


def listar_tablas(conn, schema: str = "public") -> list[str]:
    with conn.cursor() as cursor:
        cursor.execute(
            """
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = %s
              AND table_type = 'BASE TABLE'
            ORDER BY table_name
            """,
            (schema,),
        )
        return [row[0] for row in cursor.fetchall()]


def listar_columnas(conn, table: str, schema: str = "public") -> list[ColumnInfo]:
    pk_cols = set(_listar_pk_columnas(conn, table=table, schema=schema))
    fk_map = _listar_fk_mapa(conn, table=table, schema=schema)

    with conn.cursor() as cursor:
        cursor.execute(
            """
            SELECT column_name, data_type, is_nullable
            FROM information_schema.columns
            WHERE table_schema = %s
              AND table_name = %s
            ORDER BY ordinal_position
            """,
            (schema, table),
        )
        columnas: list[ColumnInfo] = []
        for nombre, tipo, nullable in cursor.fetchall():
            col_name = str(nombre)
            columnas.append(
                ColumnInfo(
                    nombre=col_name,
                    tipo=str(tipo),
                    nullable=str(nullable).upper() == "YES",
                    is_pk=col_name in pk_cols,
                    fk_ref=fk_map.get(col_name),
                )
            )
        return columnas


def _listar_pk_columnas(conn, table: str, schema: str) -> list[str]:
    with conn.cursor() as cursor:
        cursor.execute(
            """
            SELECT kcu.column_name
            FROM information_schema.table_constraints tc
            JOIN information_schema.key_column_usage kcu
              ON tc.constraint_name = kcu.constraint_name
             AND tc.table_schema = kcu.table_schema
            WHERE tc.constraint_type = 'PRIMARY KEY'
              AND tc.table_schema = %s
              AND tc.table_name = %s
            ORDER BY kcu.ordinal_position
            """,
            (schema, table),
        )
        return [row[0] for row in cursor.fetchall()]


def _listar_fk_mapa(conn, table: str, schema: str) -> dict[str, str]:
    with conn.cursor() as cursor:
        cursor.execute(
            """
            SELECT
              kcu.column_name,
              ccu.table_schema AS foreign_table_schema,
              ccu.table_name AS foreign_table_name,
              ccu.column_name AS foreign_column_name
            FROM information_schema.table_constraints tc
            JOIN information_schema.key_column_usage kcu
              ON tc.constraint_name = kcu.constraint_name
             AND tc.table_schema = kcu.table_schema
            JOIN information_schema.constraint_column_usage ccu
              ON ccu.constraint_name = tc.constraint_name
             AND ccu.table_schema = tc.table_schema
            WHERE tc.constraint_type = 'FOREIGN KEY'
              AND tc.table_schema = %s
              AND tc.table_name = %s
            """,
            (schema, table),
        )
        fk: dict[str, str] = {}
        for col, f_schema, f_table, f_col in cursor.fetchall():
            fk[str(col)] = f"{f_schema}.{f_table}({f_col})"
        return fk
