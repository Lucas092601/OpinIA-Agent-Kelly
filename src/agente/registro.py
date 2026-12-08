"""Registro de auditoría en formato JSONL (una ejecución por línea).

Los textos del usuario se guardan recortados y con correos, números largos,
claves y tokens ocultos. Nunca se registran claves de API ni encabezados.
"""

import json
import threading
from pathlib import Path


class RegistroEjecuciones:
    def __init__(self, directorio: Path, archivo: str = "ejecuciones.jsonl"):
        self.ruta = Path(directorio) / archivo
        self._bloqueo = threading.Lock()

    def escribir(self, registro: dict) -> None:
        linea = json.dumps(registro, ensure_ascii=False, default=str)
        with self._bloqueo:
            self.ruta.parent.mkdir(parents=True, exist_ok=True)
            with self.ruta.open("a", encoding="utf-8") as archivo:
                archivo.write(linea + "\n")


class RegistroEnMemoria:
    """Registro para pruebas: conserva los registros sin escribir archivos."""

    def __init__(self):
        self.registros: list[dict] = []

    def escribir(self, registro: dict) -> None:
        # Misma serialización que el registro real, para detectar valores no serializables.
        self.registros.append(json.loads(json.dumps(registro, ensure_ascii=False, default=str)))
