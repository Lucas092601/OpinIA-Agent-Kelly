"""Endpoints de OpinIA Agent: POST /agente y GET /agente/estado."""

import threading
import time
from collections import defaultdict, deque
from functools import lru_cache

from fastapi import APIRouter, Depends, HTTPException, Request

from src.agente.config import (MAX_HERRAMIENTAS, MAX_LLAMADAS_LLM, VERSION_AGENTE, cargar_env,
                               leer_configuracion)
from src.agente.esquemas import (LIMITE_CARACTERES_HISTORIAL, LIMITE_MENSAJE, LIMITE_TURNOS_HISTORIAL,
                                 RespuestaAgente, SolicitudAgente)
from src.agente.llm import ProveedorOpenAI
from src.agente.orquestador import AgenteOpinIA
from src.agente.registro import RegistroEjecuciones
from src.models import servicio_modelo


cargar_env()
router = APIRouter(tags=["OpinIA Agent"])

MENSAJE_SIN_CONFIGURACION = (
    "OpinIA Agent no está configurado: define OPENAI_API_KEY y OPENAI_MODEL en el archivo .env "
    "del backend y reinicia el servidor. El análisis directo con POST /predecir sigue disponible."
)


class LimitadorSolicitudes:
    """Ventana deslizante de 60 s por cliente, en memoria, para acotar el gasto del proveedor."""

    def __init__(self):
        self._marcas = defaultdict(deque)
        self._bloqueo = threading.Lock()

    def permitir(self, cliente: str, limite: int) -> bool:
        ahora = time.monotonic()
        with self._bloqueo:
            marcas = self._marcas[cliente]
            while marcas and ahora - marcas[0] > 60:
                marcas.popleft()
            if len(marcas) >= limite:
                return False
            marcas.append(ahora)
            return True

    def reiniciar(self) -> None:
        with self._bloqueo:
            self._marcas.clear()


limitador = LimitadorSolicitudes()


@lru_cache(maxsize=4)
def _proveedor_openai(modelo: str, tiempo_espera_s: float, reintentos: int, max_tokens: int):
    return ProveedorOpenAI(modelo, tiempo_espera_s, reintentos, max_tokens)


def obtener_proveedor():
    configuracion = leer_configuracion()
    if not configuracion.llm_disponible:
        raise HTTPException(status_code=503, detail=MENSAJE_SIN_CONFIGURACION)
    return _proveedor_openai(configuracion.modelo, configuracion.tiempo_espera_s,
                             configuracion.reintentos, configuracion.max_tokens_salida)


def obtener_registro():
    return RegistroEjecuciones(leer_configuracion().directorio_registros)


def controlar_frecuencia(request: Request):
    cliente = request.client.host if request.client else "desconocido"
    if not limitador.permitir(cliente, leer_configuracion().limite_por_minuto):
        raise HTTPException(status_code=429, detail="Demasiadas solicitudes al agente. Espera un minuto.")


@router.post("/agente", response_model=RespuestaAgente, dependencies=[Depends(controlar_frecuencia)])
def ejecutar_agente(solicitud: SolicitudAgente, proveedor=Depends(obtener_proveedor),
                    registro=Depends(obtener_registro)):
    return AgenteOpinIA(proveedor, registro).ejecutar(solicitud)


@router.get("/agente/estado")
def estado_agente():
    """Estado de configuración, sin revelar credenciales."""
    configuracion = leer_configuracion()
    return {
        "version_agente": VERSION_AGENTE,
        "llm_configurado": configuracion.llm_disponible,
        "proveedor": configuracion.proveedor,
        "modelo": configuracion.modelo,
        "modelo_original_disponible": servicio_modelo.RUTA_MODELO.is_file(),
        "limites": {
            "llamadas_llm_por_solicitud": MAX_LLAMADAS_LLM,
            "herramientas_por_solicitud": MAX_HERRAMIENTAS,
            "caracteres_por_mensaje": LIMITE_MENSAJE,
            "turnos_de_historial": LIMITE_TURNOS_HISTORIAL,
            "caracteres_de_historial": LIMITE_CARACTERES_HISTORIAL,
            "solicitudes_por_minuto": configuracion.limite_por_minuto,
        },
        "herramientas": ["predecir_sentimiento", "consultar_metricas"],
        "rutas": ["analizar_resena", "atencion_cliente", "consultar_metricas",
                  "pedir_informacion", "fuera_de_alcance"],
    }
