"""Utilidades compartidas por las pruebas de OpinIA Agent.

Las pruebas usan ProveedorGuionado: un LLM SIMULADO que devuelve decisiones
escritas aquí. El pipeline del primer parcial, las métricas y la validación del
backend son los reales.
"""

import pytest

from src.agente.registro import RegistroEnMemoria
from src.models import servicio_modelo


RESENA_CP01 = "El producto llegó roto y nadie respondió a mi reclamo"
MENSAJE_CP01 = "Analiza esta reseña y dime cómo responder al cliente: " + RESENA_CP01


def decision(intencion, herramienta=None, texto=None, metrica=None, pregunta=None):
    solicitud = None
    if herramienta is not None:
        solicitud = {"nombre": herramienta, "argumentos": {"texto": texto, "metrica": metrica}}
    return {"intencion": intencion, "herramienta": solicitud, "pregunta_aclaracion": pregunta}


def salida_atencion(sentimiento, decision_="responder", pregunta=None, resumen=None, respuesta=None):
    return {
        "decision": decision_,
        "sentimiento_citado": sentimiento,
        "resumen_caso": resumen or f"El cliente reporta un producto dañado; el modelo detectó sentimiento {sentimiento}.",
        "respuesta_sugerida": respuesta or ("Lamentamos mucho lo ocurrido. ¿Podría indicarnos su número de pedido "
                                            "para revisar su caso?"),
        "acciones_recomendadas": ["Revisar el pedido", "Contactar al cliente"],
        "pregunta_aclaracion": pregunta,
    }


def salida_analisis(sentimiento, explicacion=None, decision_="responder", pregunta=None):
    return {
        "decision": decision_,
        "sentimiento_citado": sentimiento,
        "explicacion": explicacion or f"El modelo clasificó la reseña como {sentimiento}.",
        "aspectos_clave": ["llegó roto", "nadie respondió"],
        "pregunta_aclaracion": pregunta,
    }


VARIABLES_DE_PROVEEDOR = ("LLM_PROVEEDOR", "LLM_FORMATO_SALIDA", "LLM_MODEL", "GEMINI_API_KEY", "GEMINI_MODEL",
                          "OLLAMA_MODEL", "OLLAMA_BASE_URL", "GEMINI_MODELOS_RESPALDO", "OLLAMA_MODELOS_RESPALDO")


@pytest.fixture(autouse=True)
def proveedor_por_defecto(monkeypatch):
    """Aísla las pruebas del .env local: por defecto el proveedor es openai, como en .env.example."""
    for nombre in VARIABLES_DE_PROVEEDOR:
        monkeypatch.delenv(nombre, raising=False)


@pytest.fixture
def registro():
    return RegistroEnMemoria()


@pytest.fixture
def prediccion_cp01():
    return servicio_modelo.predecir_sentimiento(RESENA_CP01)


@pytest.fixture
def cache_modelo_limpia():
    """Para pruebas que cambian la ruta del modelo: no dejan un modelo distinto en caché."""
    servicio_modelo.cargar_pipeline.cache_clear()
    yield
    servicio_modelo.cargar_pipeline.cache_clear()
