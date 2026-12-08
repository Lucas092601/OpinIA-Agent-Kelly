"""Lectura validada de las métricas reales del modelo (artifacts/metricas.json).

GET /metricas devuelve el archivo tal como está (comportamiento del primer
parcial). La herramienta consultar_metricas del agente usa esta función, que
lee el mismo archivo y comprueba los campos que va a citar.
"""

import json
import math
from pathlib import Path


RAIZ = Path(__file__).resolve().parents[2]
RUTA_METRICAS = RAIZ / "artifacts" / "metricas.json"

CAMPOS_PROPORCION = (
    "accuracy_test",
    "precision_macro_test",
    "recall_macro_test",
    "f1_macro_test",
    "f1_macro_cv",
    "f1_macro_baseline_mayoritaria",
)


class ErrorMetricas(RuntimeError):
    """Las métricas no existen o no tienen el formato esperado."""


def _proporcion(valor) -> bool:
    return isinstance(valor, (int, float)) and not isinstance(valor, bool) and math.isfinite(valor) and 0 <= valor <= 1


def leer_metricas(ruta: Path | None = None) -> dict:
    ruta = Path(ruta or RUTA_METRICAS)
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise ErrorMetricas("El archivo de métricas no existe.") from error
    except (OSError, UnicodeError, ValueError) as error:
        raise ErrorMetricas("El archivo de métricas no se pudo leer.") from error

    if not isinstance(datos, dict):
        raise ErrorMetricas("El archivo de métricas no contiene un objeto JSON.")
    faltantes = [campo for campo in CAMPOS_PROPORCION if not _proporcion(datos.get(campo))]
    if faltantes:
        raise ErrorMetricas("Faltan métricas o tienen valores inválidos: " + ", ".join(faltantes))

    clases = datos.get("clases")
    reporte = datos.get("reporte_clasificacion")
    matriz = datos.get("matriz_confusion")
    if not (isinstance(clases, list) and clases and all(isinstance(c, str) for c in clases)):
        raise ErrorMetricas("La lista de clases es inválida.")
    if not isinstance(reporte, dict) or not all(isinstance(reporte.get(c), dict) for c in clases):
        raise ErrorMetricas("El reporte por clase es inválido.")
    for clase in clases:
        if not all(_proporcion(reporte[clase].get(k)) for k in ("precision", "recall", "f1-score")):
            raise ErrorMetricas(f"Las métricas de la clase {clase} son inválidas.")
    if not (
        isinstance(matriz, list)
        and len(matriz) == len(clases)
        and all(isinstance(f, list) and len(f) == len(clases) and all(isinstance(v, int) and v >= 0 for v in f) for f in matriz)
    ):
        raise ErrorMetricas("La matriz de confusión es inválida.")
    return datos
