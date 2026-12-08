"""Patrón 1 · Tool use: catálogo cerrado de herramientas del agente.

El modelo de lenguaje solo puede solicitar una herramienta por nombre y con
argumentos estructurados. El backend busca el nombre en este registro, valida
los argumentos con Pydantic y ejecuta la función real. No existe ninguna
herramienta que lea archivos arbitrarios, ejecute comandos o realice acciones
comerciales.
"""

from dataclasses import dataclass
from typing import Callable

from pydantic import BaseModel

from src.agente.esquemas import ArgsConsultarMetricas, ArgsPredecirSentimiento
from src.models import servicio_metricas, servicio_modelo


UMBRAL_CONFIANZA = 0.5


class ErrorHerramienta(RuntimeError):
    """Fallo controlado al ejecutar una herramienta."""

    def __init__(self, codigo: str, mensaje_publico: str):
        super().__init__(mensaje_publico)
        self.codigo = codigo
        self.mensaje_publico = mensaje_publico


@dataclass(frozen=True)
class Herramienta:
    nombre: str
    descripcion: str
    argumentos: type[BaseModel]
    funcion: Callable[[BaseModel], dict]
    rutas_permitidas: frozenset[str]

    def ejecutar(self, argumentos: BaseModel) -> dict:
        if not isinstance(argumentos, self.argumentos):
            raise ErrorHerramienta("argumentos_invalidos", "Los argumentos no corresponden a la herramienta.")
        return self.funcion(argumentos)


def prioridad_sugerida(sentimiento: str, probabilidades: dict) -> str:
    """Regla de negocio del backend para ordenar la atención de reseñas."""
    if sentimiento == "negativo":
        return "alta" if probabilidades["negativo"] >= 0.6 else "media"
    if sentimiento == "neutro":
        return "media"
    return "baja"


def predecir_sentimiento(argumentos: ArgsPredecirSentimiento) -> dict:
    """Ejecuta el pipeline original del primer parcial (el mismo de POST /predecir)."""
    try:
        resultado = servicio_modelo.predecir_sentimiento(argumentos.texto)
    except (ValueError, TypeError) as error:
        raise ErrorHerramienta(
            "resena_no_clasificable",
            "La reseña no contiene palabras que el modelo pueda analizar.",
        ) from error
    except FileNotFoundError as error:
        raise ErrorHerramienta("modelo_no_disponible", "El modelo de clasificación no está disponible.") from error
    except servicio_modelo.ErrorServicioPrediccion as error:
        raise ErrorHerramienta("fallo_prediccion", "El servicio de predicción falló de forma controlada.") from error
    except Exception as error:  # noqa: BLE001 - cualquier fallo del pipeline se informa sin detalles internos
        raise ErrorHerramienta("fallo_prediccion", "El servicio de predicción no respondió correctamente.") from error

    probabilidades = resultado["probabilidades"]
    confianza = max(probabilidades.values())
    return {
        "sentimiento": resultado["sentimiento"],
        "probabilidades": probabilidades,
        "confianza": confianza,
        "confianza_baja": confianza < UMBRAL_CONFIANZA,
        "umbral_confianza": UMBRAL_CONFIANZA,
        "prioridad_sugerida": prioridad_sugerida(resultado["sentimiento"], probabilidades),
        "fuente": "artifacts/pipeline.joblib",
    }


_CAMPOS_GENERALES = ("modelo_ganador", "test_ejemplos", "train_ejemplos")
_SELECCION = {
    "resumen": ("accuracy_test", "precision_macro_test", "recall_macro_test", "f1_macro_test",
                "f1_macro_cv", "f1_macro_baseline_mayoritaria"),
    "f1_macro": ("f1_macro_test", "f1_macro_cv", "f1_macro_baseline_mayoritaria"),
    "accuracy": ("accuracy_test",),
    "precision_macro": ("precision_macro_test",),
    "recall_macro": ("recall_macro_test",),
    "por_clase": ("f1_macro_test",),
    "matriz_confusion": ("accuracy_test",),
}
_POR_CLASE = {
    "f1_macro": ("f1-score",),
    "precision_macro": ("precision",),
    "recall_macro": ("recall",),
    "por_clase": ("precision", "recall", "f1-score"),
}


def consultar_metricas(argumentos: ArgsConsultarMetricas) -> dict:
    """Lee las métricas reales de artifacts/metricas.json; no contiene cifras fijas."""
    try:
        datos = servicio_metricas.leer_metricas()
    except servicio_metricas.ErrorMetricas as error:
        raise ErrorHerramienta("fallo_metricas", "No se pudieron leer las métricas del modelo.") from error

    metrica = argumentos.metrica
    resultado = {"metrica": metrica, "fuente": "artifacts/metricas.json"}
    resultado.update({campo: datos.get(campo) for campo in _CAMPOS_GENERALES})
    resultado["valores"] = {campo: datos[campo] for campo in _SELECCION[metrica]}
    if metrica in _POR_CLASE:
        resultado["por_clase"] = {
            clase: {k: datos["reporte_clasificacion"][clase][k] for k in _POR_CLASE[metrica]}
            for clase in datos["clases"]
        }
    if metrica == "matriz_confusion":
        resultado["clases"] = datos["clases"]
        resultado["matriz_confusion"] = datos["matriz_confusion"]
    return resultado


REGISTRO_HERRAMIENTAS: dict[str, Herramienta] = {
    "predecir_sentimiento": Herramienta(
        nombre="predecir_sentimiento",
        descripcion="Clasifica una reseña con el pipeline entrenado del primer parcial.",
        argumentos=ArgsPredecirSentimiento,
        funcion=predecir_sentimiento,
        rutas_permitidas=frozenset({"analizar_resena", "atencion_cliente"}),
    ),
    "consultar_metricas": Herramienta(
        nombre="consultar_metricas",
        descripcion="Devuelve métricas reales de evaluación del modelo.",
        argumentos=ArgsConsultarMetricas,
        funcion=consultar_metricas,
        rutas_permitidas=frozenset({"consultar_metricas"}),
    ),
}


def valores_porcentaje(resultado: dict) -> list[float]:
    """Todas las cifras reales (en %) que un especialista puede citar."""
    valores = []

    def recorrer(obj):
        if isinstance(obj, bool):
            return
        if isinstance(obj, (int, float)) and 0 <= obj <= 1:
            valores.append(round(obj * 100, 4))
        elif isinstance(obj, dict):
            for v in obj.values():
                recorrer(v)
        elif isinstance(obj, list):
            for v in obj:
                recorrer(v)

    recorrer({k: v for k, v in resultado.items() if k not in ("matriz_confusion",)})
    return valores
