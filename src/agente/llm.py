"""Proveedores de lenguaje del agente.

ProveedorOpenAI llama a la Responses API mediante client.responses.parse con
Structured Outputs (text_format = modelo Pydantic).
ProveedorChatCompatible usa Chat Completions con la API compatible con OpenAI
de Gemini (plan gratuito) u Ollama (local). Pide la salida con el esquema JSON
(json_schema) o, si el modelo no lo admite bien, como objeto JSON (json_object);
en ambos casos el backend la valida con el mismo modelo Pydantic. Si el modelo
principal está saturado o no responde, prueba los modelos de respaldo configurados
y lo deja indicado en el resultado.
Los errores del SDK se traducen a códigos controlados sin copiar el mensaje
original, que podría incluir fragmentos de la clave o detalles internos.
"""

import json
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
        # Modelos que fallaron antes de este error cuando hay modelos de respaldo.
        self.modelos_fallidos: list[dict] = []


@dataclass
class ResultadoLLM:
    datos: dict | str
    id_respuesta: str | None = None
    modelo_respuesta: str | None = None
    tokens: dict = field(default_factory=dict)
    # Modelo que respondió y modelos que fallaron antes (solo con modelos de respaldo).
    modelo_usado: str | None = None
    modelos_fallidos: list[dict] = field(default_factory=list)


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

# Fallos propios de un modelo concreto (saturado, inexistente, lento o sin cupo): otro modelo
# del mismo proveedor puede responder. Una clave inválida, la falta de crédito o la falta de
# conexión afectan a todos los modelos, así que con ellos no se cambia de modelo.
CODIGOS_CAMBIO_DE_MODELO = frozenset({
    "llm_error_proveedor", "llm_modelo_no_disponible", "llm_tiempo_agotado", "llm_limite_solicitudes",
})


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
        # Gemini responde 400 (no 401) cuando la clave no es válida.
        if "API_KEY_INVALID" in str(getattr(error, "body", "")):
            return error_llm("llm_autenticacion")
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


class ProveedorChatCompatible:
    """Chat Completions compatible con OpenAI (Gemini gratuito u Ollama local)."""

    modalidad = "real"

    def __init__(self, nombre: str, modelo: str, base_url: str, variable_clave: str | None,
                 tiempo_espera_s: float = 30.0, reintentos: int = 1, max_tokens_salida: int = 1200,
                 formato_salida: str = "json_schema", cliente=None, modelos_respaldo=()):
        if not modelo:
            raise ValueError("Falta el modelo del proveedor.")
        if formato_salida not in ("json_schema", "json_object"):
            raise ValueError("formato_salida debe ser json_schema o json_object.")
        self.nombre = nombre
        self.modelo = modelo
        self.modelos_respaldo = tuple(m for m in modelos_respaldo if m and m != modelo)
        self.max_tokens_salida = max_tokens_salida
        self.formato_salida = formato_salida
        if cliente is None:
            from openai import OpenAI

            if variable_clave:
                clave = (os.environ.get(variable_clave) or "").strip()
                if not clave:
                    raise ValueError(f"Falta {variable_clave}.")
            else:
                clave = "local"  # Ollama no usa clave, pero el SDK exige un valor.
            cliente = OpenAI(api_key=clave, base_url=base_url, timeout=tiempo_espera_s,
                             max_retries=reintentos)
        self._cliente = cliente

    def __repr__(self) -> str:  # nunca muestra el cliente ni la clave
        return f"ProveedorChatCompatible(nombre={self.nombre!r}, modelo={self.modelo!r})"

    def _mensajes(self, instrucciones: str, entrada: str, esquema: type[BaseModel]) -> list[dict]:
        sistema = instrucciones
        if self.formato_salida == "json_object":
            sistema += ("\n\nResponde únicamente con un objeto JSON que cumpla este esquema "
                        "(todos los campos son obligatorios; usa null cuando no corresponda):\n"
                        + json.dumps(esquema.model_json_schema(), ensure_ascii=False))
        return [{"role": "system", "content": sistema}, {"role": "user", "content": entrada}]

    def generar(self, *, etapa: str, instrucciones: str, entrada: str,
                esquema: type[BaseModel]) -> ResultadoLLM:
        """Prueba el modelo principal y, si falla por un motivo propio del modelo, los de respaldo."""
        mensajes = self._mensajes(instrucciones, entrada, esquema)
        candidatos = (self.modelo, *self.modelos_respaldo)
        fallidos: list[dict] = []
        for indice, modelo in enumerate(candidatos):
            try:
                resultado = self._generar_con(modelo, mensajes, esquema)
            except ErrorLLM as error:
                if error.codigo in CODIGOS_CAMBIO_DE_MODELO and indice + 1 < len(candidatos):
                    fallidos.append({"modelo": modelo, "codigo": error.codigo})
                    continue
                error.modelos_fallidos = fallidos
                raise
            resultado.modelo_usado = modelo
            resultado.modelos_fallidos = fallidos
            return resultado
        raise error_llm("llm_error")  # no se alcanza: siempre hay al menos un candidato

    def _generar_con(self, modelo: str, mensajes: list[dict], esquema: type[BaseModel]) -> ResultadoLLM:
        try:
            if self.formato_salida == "json_schema":
                respuesta = self._cliente.chat.completions.parse(
                    model=modelo, messages=mensajes, response_format=esquema,
                    max_tokens=self.max_tokens_salida)
            else:
                respuesta = self._cliente.chat.completions.create(
                    model=modelo, messages=mensajes, response_format={"type": "json_object"},
                    max_tokens=self.max_tokens_salida)
        except Exception as error:  # noqa: BLE001 - se traduce a un código controlado
            raise traducir_error_openai(error) from None

        opciones = getattr(respuesta, "choices", None) or []
        if not opciones:
            raise error_llm("llm_sin_salida_estructurada")
        opcion = opciones[0]
        if getattr(opcion, "finish_reason", None) == "length":
            raise error_llm("llm_respuesta_incompleta")
        mensaje = getattr(opcion, "message", None)
        if mensaje is None or getattr(mensaje, "refusal", None):
            raise error_llm("llm_sin_salida_estructurada")

        if self.formato_salida == "json_schema":
            analizado = getattr(mensaje, "parsed", None)
        else:
            contenido = getattr(mensaje, "content", None)
            if not contenido:
                raise error_llm("llm_sin_salida_estructurada")
            try:
                analizado = esquema.model_validate_json(_sin_cercas(contenido))
            except ValidationError:
                raise error_llm("llm_respuesta_malformada") from None
        if analizado is None:
            raise error_llm("llm_sin_salida_estructurada")

        uso = getattr(respuesta, "usage", None)
        tokens = {}
        if uso is not None:
            tokens = {"entrada": getattr(uso, "prompt_tokens", None),
                      "salida": getattr(uso, "completion_tokens", None)}
        datos = analizado.model_dump(mode="json") if isinstance(analizado, BaseModel) else analizado
        return ResultadoLLM(datos=datos, id_respuesta=getattr(respuesta, "id", None),
                            modelo_respuesta=getattr(respuesta, "model", None), tokens=tokens)


def _sin_cercas(texto: str) -> str:
    """Quita una cerca de código Markdown (```json ... ```) si el modelo la agrega."""
    texto = texto.strip()
    if texto.startswith("```"):
        texto = texto.split("\n", 1)[1] if "\n" in texto else ""
        if texto.rstrip().endswith("```"):
            texto = texto.rstrip()[:-3]
    return texto.strip()


def crear_proveedor(configuracion, cliente=None):
    """Construye el proveedor indicado por la configuración (sin llamar a la red)."""
    if configuracion.api == "responses":
        return ProveedorOpenAI(configuracion.modelo, configuracion.tiempo_espera_s,
                               configuracion.reintentos, configuracion.max_tokens_salida, cliente=cliente)
    return ProveedorChatCompatible(
        configuracion.proveedor, configuracion.modelo, configuracion.base_url, configuracion.variable_clave,
        configuracion.tiempo_espera_s, configuracion.reintentos, configuracion.max_tokens_salida,
        configuracion.formato_salida, cliente=cliente,
        modelos_respaldo=getattr(configuracion, "modelos_respaldo", ()))
