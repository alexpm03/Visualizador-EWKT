import json
from datetime import datetime
from pathlib import Path


class HistorialConsultas:
    def __init__(self, ruta_archivo=None, limite=50):
        self.ruta_archivo = Path(ruta_archivo or "historial_consultas.json")
        self.limite = limite
        self._entradas = self._cargar()

    def _cargar(self):
        if not self.ruta_archivo.exists():
            return []

        try:
            with self.ruta_archivo.open("r", encoding="utf-8") as archivo:
                data = json.load(archivo)
        except (OSError, json.JSONDecodeError):
            return []

        if not isinstance(data, list):
            return []

        entradas_validas = []
        for entrada in data:
            if not isinstance(entrada, dict):
                continue
            sql = (entrada.get("sql") or "").strip()
            timestamp = entrada.get("timestamp") or ""
            if sql:
                entradas_validas.append({
                    "sql": sql,
                    "timestamp": timestamp,
                })
        return entradas_validas[:self.limite]

    def _guardar(self):
        with self.ruta_archivo.open("w", encoding="utf-8") as archivo:
            json.dump(self._entradas, archivo, ensure_ascii=False, indent=2)

    def listar(self):
        return list(self._entradas)

    def agregar(self, sql):
        sql_limpio = (sql or "").strip()
        if not sql_limpio:
            return False

        if self._entradas and self._entradas[0]["sql"] == sql_limpio:
            return False

        self._entradas.insert(0, {
            "sql": sql_limpio,
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        })
        self._entradas = self._entradas[:self.limite]
        self._guardar()
        return True

    def borrar(self, index):
        if index < 0 or index >= len(self._entradas):
            return False

        self._entradas.pop(index)
        self._guardar()
        return True

    def limpiar(self):
        self._entradas = []
        self._guardar()
