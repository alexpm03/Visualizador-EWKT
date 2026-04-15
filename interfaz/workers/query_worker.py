from PySide6.QtCore import QObject, Signal


class QueryWorker(QObject):
    finished = Signal(dict)
    failed = Signal(str)

    def __init__(self, visor, conn, sql, height):
        super().__init__()
        self.visor = visor
        self.conn = conn
        self.sql = sql
        self.height = height

    def run(self):
        try:
            resultados, sql_elapsed, summary = self.visor.ejecutar_sql(self.sql, self.conn)
            if resultados is None:
                self.finished.emit(summary)
                return

            prepared, stats, parse_times = self.visor.preparar_datos_consulta(
                resultados,
                height=self.height
            )
            self.finished.emit({
                "summary": summary,
                "prepared": prepared,
                "stats": stats,
                "sql": self.sql,
                "sql_elapsed": sql_elapsed,
                "parse_times": parse_times,
            })
        except Exception as exc:
            self.failed.emit(str(exc))

