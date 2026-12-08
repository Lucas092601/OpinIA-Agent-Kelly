"""Servicio de predicción del modelo OpinIA.

Es el único punto de carga y uso del pipeline entrenado del primer parcial.
Lo utilizan el endpoint POST /predecir y la herramienta predecir_sentimiento
del agente, de modo que ambos obtienen exactamente el mismo resultado.

Antes de deserializar el artefacto se comprueba su SHA-256 contra el valor
registrado por Kelly en resultados_finales_kelly_entrega/manifest.json:
joblib ejecuta código al cargar, por lo que no se carga ningún archivo
que no coincida con un artefacto registrado por el equipo.
"""

import hashlib
import json
import math
from functools import lru_cache
from pathlib import Path

import joblib


RAIZ = Path(__file__).resolve().parents[2]
RUTA_MODELO = RAIZ / "artifacts" / "pipeline.joblib"
RUTA_MANIFIESTO = RAIZ / "resultados_finales_kelly_entrega" / "manifest.json"
CLASES_ESPERADAS = {"negativo", "neutro", "positivo"}


class ErrorServicioPrediccion(RuntimeError):
    """Fallo controlado del servicio de predicción (modelo ausente, alterado o inválido)."""


def _sha256(ruta: Path) -> str:
    return hashlib.sha256(ruta.read_bytes()).hexdigest()


def hashes_registrados() -> dict[Path, str]:
    """Hashes de artefactos registrados en el manifiesto versionado de Kelly."""
    try:
        manifiesto = json.loads(RUTA_MANIFIESTO.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ErrorServicioPrediccion("No se pudo leer el registro de artefactos confiables.") from error
    registrados = {}
    for relativa, valor in (manifiesto.get("sha256_produccion_despues") or {}).items():
        registrados[(RAIZ / relativa.replace("\\", "/")).resolve()] = str(valor)
    if manifiesto.get("sha256_pipeline_nuevo"):
        ruta = RAIZ / "artifacts_finales_kelly_entrega" / "pipeline.joblib"
        registrados[ruta.resolve()] = str(manifiesto["sha256_pipeline_nuevo"])
    return registrados


def verificar_integridad(ruta: Path) -> None:
    esperado = hashes_registrados().get(Path(ruta).resolve())
    if esperado is None:
        raise ErrorServicioPrediccion("El artefacto del modelo no está registrado como confiable.")
    if _sha256(Path(ruta)) != esperado:
        raise ErrorServicioPrediccion("El artefacto del modelo no coincide con el registrado.")


@lru_cache(maxsize=1)
def cargar_pipeline():
    if not RUTA_MODELO.exists():
        raise FileNotFoundError(
            f"No se encontró el modelo: {RUTA_MODELO.name}"
        )
    verificar_integridad(RUTA_MODELO)
    # Cargar exclusivamente modelos creados por nuestro equipo.
    return joblib.load(RUTA_MODELO)


def predecir_sentimiento(texto: str):
    """Clasifica una reseña con el pipeline original.

    Errores:
      ValueError / TypeError: el texto no es válido para el NLP (entrada del usuario).
      FileNotFoundError: el artefacto no existe.
      ErrorServicioPrediccion: artefacto no confiable o salida del modelo inválida.
    """
    if not isinstance(texto, str) or not texto.strip():
        raise ValueError("Debes ingresar una reseña válida.")

    modelo = cargar_pipeline()

    sentimiento = str(modelo.predict([texto])[0])

    probabilidades = modelo.predict_proba([texto])[0]

    clases = [
        str(clase)
        for clase in modelo.classes_
    ]

    resultado = {
        "sentimiento": sentimiento,
        "probabilidades": {
            clase: float(probabilidad)
            for clase, probabilidad in zip(
                clases, probabilidades
            )
        }
    }
    _validar_salida(resultado)
    return resultado


def _validar_salida(resultado: dict) -> None:
    """Comprueba que la salida del modelo sea coherente antes de usarla."""
    probabilidades = resultado["probabilidades"]
    if set(probabilidades) != CLASES_ESPERADAS:
        raise ErrorServicioPrediccion("El modelo devolvió clases inesperadas.")
    valores = list(probabilidades.values())
    if not all(math.isfinite(v) and 0.0 <= v <= 1.0 for v in valores):
        raise ErrorServicioPrediccion("El modelo devolvió probabilidades inválidas.")
    if not math.isclose(sum(valores), 1.0, abs_tol=1e-6):
        raise ErrorServicioPrediccion("Las probabilidades del modelo no suman 1.")
    if resultado["sentimiento"] != max(probabilidades, key=probabilidades.get):
        raise ErrorServicioPrediccion("La etiqueta no corresponde a la probabilidad más alta.")
