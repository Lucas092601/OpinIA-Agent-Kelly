"""Proveedores gratuitos (Gemini y Ollama) por Chat Completions, probados sin red."""

import json
from types import SimpleNamespace

import httpx2
import openai
import pytest
from fastapi.testclient import TestClient

from api import agente as api_agente
from api.main import app
from src.agente.config import leer_configuracion
from src.agente.esquemas import DecisionRouter
from src.agente.llm import ErrorLLM, ProveedorChatCompatible, ProveedorOpenAI, crear_proveedor


SECRETO = "AIza-SECRETO-DE-PRUEBA-GEMINI-1234567890"
_SOLICITUD = httpx2.Request("POST", "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions")
DECISION = DecisionRouter(intencion="fuera_de_alcance", herramienta=None, pregunta_aclaracion=None)


class ClienteChatFalso:
    def __init__(self, resultado=None, error=None):
        self.llamadas = []
        self._resultado, self._error = resultado, error
        self.chat = SimpleNamespace(completions=self)

    def _responder(self, metodo, argumentos):
        self.llamadas.append((metodo, argumentos))
        if self._error:
            raise self._error
        return self._resultado

    def parse(self, **argumentos):
        return self._responder("parse", argumentos)

    def create(self, **argumentos):
        return self._responder("create", argumentos)


def _respuesta(mensaje, finish_reason="stop"):
    return SimpleNamespace(id="chatcmpl-prueba", model="gemini-prueba",
                           choices=[SimpleNamespace(finish_reason=finish_reason, message=mensaje)],
                           usage=SimpleNamespace(prompt_tokens=90, completion_tokens=12))


def _proveedor(cliente, formato="json_schema"):
    return ProveedorChatCompatible("gemini", "gemini-prueba", "https://ejemplo.invalid/", "GEMINI_API_KEY",
                                   max_tokens_salida=800, formato_salida=formato, cliente=cliente)


def test_configuracion_gemini(monkeypatch):
    monkeypatch.setenv("LLM_PROVEEDOR", "gemini")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-prueba")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    configuracion = leer_configuracion()
    assert (configuracion.api, configuracion.variable_clave) == ("chat", "GEMINI_API_KEY")
    assert configuracion.base_url == "https://generativelanguage.googleapis.com/v1beta/openai/"
    assert not configuracion.llm_disponible
    monkeypatch.setenv("GEMINI_API_KEY", SECRETO)
    assert leer_configuracion().llm_disponible


def test_configuracion_ollama_no_necesita_clave(monkeypatch):
    monkeypatch.setenv("LLM_PROVEEDOR", "ollama")
    monkeypatch.setenv("OLLAMA_MODEL", "modelo-local")
    configuracion = leer_configuracion()
    assert configuracion.llm_disponible and configuracion.variable_clave is None
    assert configuracion.base_url == "http://localhost:11434/v1/"
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://127.0.0.1:9999/v1/")
    assert leer_configuracion().base_url == "http://127.0.0.1:9999/v1/"


def test_proveedor_desconocido_no_se_habilita(monkeypatch):
    monkeypatch.setenv("LLM_PROVEEDOR", "proveedor-inventado")
    monkeypatch.setenv("LLM_MODEL", "x")
    configuracion = leer_configuracion()
    assert not configuracion.proveedor_valido and not configuracion.llm_disponible
    assert "LLM_PROVEEDOR debe ser uno de" in api_agente.mensaje_sin_configuracion(configuracion)


def test_formato_desconocido_vuelve_a_json_schema(monkeypatch):
    monkeypatch.setenv("LLM_PROVEEDOR", "gemini")
    monkeypatch.setenv("LLM_FORMATO_SALIDA", "texto-libre")
    assert leer_configuracion().formato_salida == "json_schema"


def test_fabrica_elige_la_api_sin_llamar_a_la_red(monkeypatch):
    monkeypatch.setenv("LLM_PROVEEDOR", "gemini")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-prueba")
    monkeypatch.setenv("GEMINI_API_KEY", SECRETO)
    proveedor = crear_proveedor(leer_configuracion())
    assert isinstance(proveedor, ProveedorChatCompatible)
    assert (proveedor.nombre, proveedor.modelo, proveedor.modalidad) == ("gemini", "gemini-prueba", "real")
    assert SECRETO not in repr(proveedor)
    monkeypatch.setenv("LLM_PROVEEDOR", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-fabrica-1234567890")
    monkeypatch.setenv("OPENAI_MODEL", "modelo-x")
    assert isinstance(crear_proveedor(leer_configuracion()), ProveedorOpenAI)


def test_falta_la_clave_de_gemini(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        ProveedorChatCompatible("gemini", "gemini-prueba", "https://ejemplo.invalid/", "GEMINI_API_KEY")


def test_json_schema_usa_parse_con_el_esquema_pydantic():
    cliente = ClienteChatFalso(_respuesta(SimpleNamespace(parsed=DECISION, refusal=None, content="{}")))
    salida = _proveedor(cliente).generar(etapa="router", instrucciones="INSTRUCCIONES", entrada="ENTRADA",
                                         esquema=DecisionRouter)
    metodo, argumentos = cliente.llamadas[0]
    assert metodo == "parse" and len(cliente.llamadas) == 1
    assert argumentos == {"model": "gemini-prueba", "response_format": DecisionRouter, "max_tokens": 800,
                          "messages": [{"role": "system", "content": "INSTRUCCIONES"},
                                       {"role": "user", "content": "ENTRADA"}]}
    assert salida.datos == DECISION.model_dump(mode="json")
    assert (salida.id_respuesta, salida.modelo_respuesta) == ("chatcmpl-prueba", "gemini-prueba")
    assert salida.tokens == {"entrada": 90, "salida": 12}


@pytest.mark.parametrize("contenido", [
    json.dumps(DECISION.model_dump(mode="json")),
    "```json\n" + json.dumps(DECISION.model_dump(mode="json")) + "\n```",
])
def test_json_object_valida_localmente_con_pydantic(contenido):
    cliente = ClienteChatFalso(_respuesta(SimpleNamespace(content=contenido, refusal=None)))
    salida = _proveedor(cliente, "json_object").generar(etapa="router", instrucciones="INSTRUCCIONES",
                                                        entrada="ENTRADA", esquema=DecisionRouter)
    metodo, argumentos = cliente.llamadas[0]
    assert metodo == "create" and argumentos["response_format"] == {"type": "json_object"}
    sistema = argumentos["messages"][0]["content"]
    assert sistema.startswith("INSTRUCCIONES") and '"intencion"' in sistema
    assert salida.datos == DECISION.model_dump(mode="json")


@pytest.mark.parametrize("formato, respuesta, codigo", [
    ("json_schema", _respuesta(SimpleNamespace(parsed=None, refusal=None)), "llm_sin_salida_estructurada"),
    ("json_schema", _respuesta(SimpleNamespace(parsed=None, refusal="No puedo ayudar")), "llm_sin_salida_estructurada"),
    ("json_schema", _respuesta(SimpleNamespace(parsed=None, refusal=None), "length"), "llm_respuesta_incompleta"),
    ("json_schema", SimpleNamespace(choices=[]), "llm_sin_salida_estructurada"),
    ("json_object", _respuesta(SimpleNamespace(content='{"intencion": "volar"}', refusal=None)),
     "llm_respuesta_malformada"),
    ("json_object", _respuesta(SimpleNamespace(content="no es JSON", refusal=None)), "llm_respuesta_malformada"),
    ("json_object", _respuesta(SimpleNamespace(content="", refusal=None)), "llm_sin_salida_estructurada"),
])
def test_respuestas_invalidas_se_rechazan(formato, respuesta, codigo):
    with pytest.raises(ErrorLLM) as error:
        _proveedor(ClienteChatFalso(respuesta), formato).generar(etapa="router", instrucciones="i",
                                                                  entrada="e", esquema=DecisionRouter)
    assert error.value.codigo == codigo


@pytest.mark.parametrize("error, codigo", [
    (openai.BadRequestError("API key not valid", response=httpx2.Response(400, request=_SOLICITUD),
                            body=[{"error": {"code": 400, "status": "INVALID_ARGUMENT",
                                             "details": [{"reason": "API_KEY_INVALID"}]}}]), "llm_autenticacion"),
    (openai.BadRequestError("Request contains an invalid argument.", response=httpx2.Response(400, request=_SOLICITUD),
                            body=[{"error": {"code": 400, "status": "INVALID_ARGUMENT"}}]), "llm_solicitud_rechazada"),
    (openai.RateLimitError("RESOURCE_EXHAUSTED", response=httpx2.Response(429, request=_SOLICITUD),
                           body=[{"error": {"code": 429, "status": "RESOURCE_EXHAUSTED"}}]), "llm_limite_solicitudes"),
    (openai.APIConnectionError(request=httpx2.Request("POST", "http://localhost:11434/v1/chat/completions")),
     "llm_conexion"),
    (openai.NotFoundError("model not found", response=httpx2.Response(404, request=_SOLICITUD), body=None),
     "llm_modelo_no_disponible"),
])
def test_errores_de_gemini_y_ollama(error, codigo):
    with pytest.raises(ErrorLLM) as capturado:
        _proveedor(ClienteChatFalso(error=error)).generar(etapa="router", instrucciones="i", entrada="e",
                                                          esquema=DecisionRouter)
    assert capturado.value.codigo == codigo
    assert capturado.value.__cause__ is None


def test_estado_y_503_con_gemini_sin_clave(monkeypatch):
    monkeypatch.setenv("LLM_PROVEEDOR", "gemini")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-prueba")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    api_agente.limitador.reiniciar()
    cliente = TestClient(app)
    estado = cliente.get("/agente/estado").json()
    assert (estado["proveedor"], estado["api"], estado["llm_configurado"]) == ("gemini", "chat", False)
    respuesta = cliente.post("/agente", json={"mensaje": "Hola"})
    assert respuesta.status_code == 503 and "GEMINI_API_KEY" in respuesta.json()["detail"]
    monkeypatch.setenv("GEMINI_API_KEY", SECRETO)
    estado = cliente.get("/agente/estado")
    assert estado.json()["llm_configurado"] is True and SECRETO not in estado.text
