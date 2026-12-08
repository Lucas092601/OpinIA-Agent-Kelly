"""Proveedor de lenguaje del agente.

ProveedorOpenAI llama a la Responses API mediante client.responses.parse con
Structured Outputs (text_format = modelo Pydantic). Los errores del SDK se
traducen a códigos controlados sin copiar el mensaje original, que podría
incluir fragmentos de la clave o detalles internos.
"""

import os
from dataclasses import dataclass, field
from typing import Protocol

from pydantic import BaseModel, ValidationError


class ErrorLLM(RuntimeError):
    """Fallo controlado del proveedor de lenguaje."""

    def __init__(self, codigo: str, mensaje_publico: str):
        super().__init__(mensaje_publico)
        self.codigo = codigo
        self.mensaje_publico = mensaje_publico


@dataclass
class ResultadoLLM:
    datos: dict | str
    id_respuesta: str | None = None
    modelo_respuesta: str | None = None
    tokens: dict = field(default_factory=dict)


class ProveedorLLM(Protocol):
    nombre: str
    modelo: str | None
    modalidad: str

    def generar(self, *, etapa: str, instrucciones: str, entrada: str,
                esquema: type[BaseModel]) -> ResultadoLLM: ...


_MENSAJES = {
    "llm_autenticacion": "El servicio de lenguaje rechazó la credencial configurada en el backend.",
    "llm_permiso": "La cuenta configurada no tiene permiso para usar el modelo de lenguaje.",
    "llm_modelo_no_disponible": "El modelo de lenguaje configurado no está disponible para esta cuenta.",
    "llm_sin_credito": "La cuenta del servicio de lenguaje no tiene crédito disponible.",
    "llm_limite_solicitudes": "El servicio de lenguaje alcanzó su límite de solicitudes. Inténtalo en unos segundos.",
    "llm_tiempo_agotado": "El servicio de lenguaje no respondió a tiempo.",
    "llm_conexion": "No se pudo conectar con el servicio de lenguaje.",
    "llm_solicitud_rechazada": "El servicio de lenguaje rechazó la solicitud.",
    "llm_respuesta_incompleta": "El servicio de lenguaje devolvió una respuesta incompleta.",
    "llm_respuesta_malformada": "El servicio de lenguaje devolvió una respuesta con formato inválido.",
    "llm_sin_salida_estructurada": "El servicio de lenguaje no devolvió una decisión estructurada.",
    "llm_error_proveedor": "El servicio de lenguaje tuvo un error interno.",
    "llm_error": "Error inesperado al consultar el servicio de lenguaje.",
}


CODIGOS_SIN_CREDITO = frozenset({"insufficient_quota", "credit_balance_exhausted", "billing_hard_limit_reached"})


def error_llm(codigo: str) -> ErrorLLM:
    return ErrorLLM(codigo, _MENSAJES.get(codigo, _MENSAJES["llm_error"]))


def traducir_error_openai(error: Exception) -> ErrorLLM:
    """Clasifica una excepción del SDK de OpenAI sin incluir su texto."""
    import openai

    if isinstance(error, ValidationError):
        return error_llm("llm_respuesta_malformada")
    if isinstance(error, openai.AuthenticationError):
        return error_llm("llm_autenticacion")
    if isinstance(error, openai.PermissionDeniedError):
        return error_llm("llm_permiso")
    if isinstance(error, openai.NotFoundError):
        return error_llm("llm_modelo_no_disponible")
    if isinstance(error, openai.RateLimitError):
        # Sin saldo, OpenAI responde 429 con type "insufficient_quota" y un code variable
        # (p. ej. "credit_balance_exhausted"): no es un límite temporal y reintentar no sirve.
        if (getattr(error, "code", None) in CODIGOS_SIN_CREDITO
                or getattr(error, "type", None) == "insufficient_quota"):
            return error_llm("llm_sin_credito")
        return error_llm("llm_limite_solicitudes")
    if isinstance(error, openai.APITimeoutError):
        return error_llm("llm_tiempo_agotado")
    if isinstance(error, openai.APIConnectionError):
        return error_llm("llm_conexion")
    if isinstance(error, (openai.BadRequestError, openai.UnprocessableEntityError)):
        return error_llm("llm_solicitud_rechazada")
    if isinstance(error, (openai.LengthFinishReasonError, openai.ContentFilterFinishReasonError)):
        return error_llm("llm_respuesta_incompleta")
    if isinstance(error, openai.APIStatusError):
        return error_llm("llm_error_proveedor")
    return error_llm("llm_error")


class ProveedorOpenAI:
    nombre = "openai"
    modalidad = "real"

    def __init__(self, modelo: str, tiempo_espera_s: float = 30.0, reintentos: int = 1,
                 max_tokens_salida: int = 1200, cliente=None):
        if not modelo:
            raise ValueError("Falta OPENAI_MODEL.")
        self.modelo = modelo
        self.max_tokens_salida = max_tokens_salida
        if cliente is None:
            from openai import OpenAI

            clave = (os.environ.get("OPENAI_API_KEY") or "").strip()
            if not clave:
                raise ValueError("Falta OPENAI_API_KEY.")
            cliente = OpenAI(api_key=clave, timeout=tiempo_espera_s, max_retries=reintentos)
        self._cliente = cliente

    def __repr__(self) -> str:  # nunca muestra el cliente ni la clave
        return f"ProveedorOpenAI(modelo={self.modelo!r})"

    def generar(self, *, etapa: str, instrucciones: str, entrada: str,
                esquema: type[BaseModel]) -> ResultadoLLM:
        try:
            respuesta = self._cliente.responses.parse(
                model=self.modelo,
                instructions=instrucciones,
                input=entrada,
                text_format=esquema,
                max_output_tokens=self.max_tokens_salida,
                store=False,
            )
        except Exception as error:  # noqa: BLE001 - se traduce a un código controlado
            raise traducir_error_openai(error) from None

        if getattr(respuesta, "status", "completed") == "incomplete":
            raise error_llm("llm_respuesta_incompleta")
        analizado = getattr(respuesta, "output_parsed", None)
        if analizado is None:
            raise error_llm("llm_sin_salida_estructurada")

        uso = getattr(respuesta, "usage", None)
        tokens = {}
        if uso is not None:
            tokens = {
                "entrada": getattr(uso, "input_tokens", None),
                "salida": getattr(uso, "output_tokens", None),
            }
        datos = analizado.model_dump(mode="json") if isinstance(analizado, BaseModel) else analizado
        return ResultadoLLM(
            datos=datos,
            id_respuesta=getattr(respuesta, "id", None),
            modelo_respuesta=getattr(respuesta, "model", None),
            tokens=tokens,
        )
