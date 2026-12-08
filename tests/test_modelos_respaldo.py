"""Modelos de respaldo: si el modelo principal de Gemini u Ollama falla por un motivo
propio del modelo (saturado, inexistente, lento o sin cupo), se prueba el siguiente.
Todo sin red: el cliente del SDK es un doble que responde según el modelo pedido."""

from types import SimpleNamespace

import httpx2
import openai
import pytest
from fastapi.testclient import TestClient

from api import agente as api_agente
from api.main import app
from src.agente.config import leer_configuracion
from src.agente.esquemas import DecisionRouter, SolicitudAgente
from src.agente.llm import ErrorLLM, ProveedorChatCompatible, crear_proveedor
from src.agente.orquestador import AgenteOpinIA
from src.agente.registro import RegistroEnMemoria


_SOLICITUD = httpx2.Request("POST", "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions")
DECISION = DecisionRouter(intencion="fuera_de_alcance", herramienta=None, pregunta_aclaracion=None)


def _error_503():
    return openai.InternalServerError("UNAVAILABLE", response=httpx2.Response(503, request=_SOLICITUD), body=None)


def _respuesta_ok(modelo):
    mensaje = SimpleNamespace(parsed=DECISION, refusal=None, content=None)
    return SimpleNamespace(id=f"id-{modelo}", model=modelo,
                           choices=[SimpleNamespace(finish_reason="stop", message=mensaje)],
                           usage=SimpleNamespace(prompt_tokens=50, completion_tokens=10))


class ClientePorModelo:
    """Responde con un error o con una decisión válida según el modelo solicitado."""

    def __init__(self, errores: dict):
        self.errores = errores
        self.modelos_pedidos = []
        self.chat = SimpleNamespace(completions=self)

    def parse(self, **argumentos):
        modelo = argumentos["model"]
        self.modelos_pedidos.append(modelo)
        if modelo in self.errores:
            raise self.errores[modelo]
        return _respuesta_ok(modelo)


def _proveedor(cliente, respaldo=("respaldo-1", "respaldo-2")):
    return ProveedorChatCompatible("gemini", "principal", "https://ejemplo.invalid/", "GEMINI_API_KEY",
                                   cliente=cliente, modelos_respaldo=respaldo)


def _generar(proveedor):
    return proveedor.generar(etapa="router", instrucciones="i", entrada="e", esquema=DecisionRouter)


def test_lista_de_respaldo_desde_el_entorno(monkeypatch):
    monkeypatch.setenv("LLM_PROVEEDOR", "gemini")
    monkeypatch.setenv("GEMINI_MODEL", "principal")
    monkeypatch.setenv("GEMINI_MODELOS_RESPALDO", " b , principal, b,, c, d, e ")
    # Sin vacíos, sin repetidos, sin el principal y como máximo tres.
    assert leer_configuracion().modelos_respaldo == ("b", "c", "d")
    monkeypatch.delenv("GEMINI_MODELOS_RESPALDO")
    assert leer_configuracion().modelos_respaldo == ()
    monkeypatch.setenv("LLM_PROVEEDOR", "openai")
    monkeypatch.setenv("GEMINI_MODELOS_RESPALDO", "b")
    assert leer_configuracion().modelos_respaldo == ()


def test_la_fabrica_pasa_los_modelos_de_respaldo(monkeypatch):
    monkeypatch.setenv("LLM_PROVEEDOR", "gemini")
    monkeypatch.setenv("GEMINI_MODEL", "principal")
    monkeypatch.setenv("GEMINI_MODELOS_RESPALDO", "respaldo-1,respaldo-2")
    monkeypatch.setenv("GEMINI_API_KEY", "AIza-SECRETO-DE-PRUEBA-GEMINI-1234567890")
    proveedor = crear_proveedor(leer_configuracion(), cliente=ClientePorModelo({}))
    assert proveedor.modelos_respaldo == ("respaldo-1", "respaldo-2")


def test_modelo_saturado_pasa_al_respaldo():
    cliente = ClientePorModelo({"principal": _error_503()})
    resultado = _generar(_proveedor(cliente))
    assert cliente.modelos_pedidos == ["principal", "respaldo-1"]
    assert resultado.modelo_usado == "respaldo-1"
    assert resultado.modelos_fallidos == [{"modelo": "principal", "codigo": "llm_error_proveedor"}]
    assert resultado.datos["intencion"] == "fuera_de_alcance"


@pytest.mark.parametrize("error, codigo", [
    (openai.NotFoundError("model not found", response=httpx2.Response(404, request=_SOLICITUD), body=None),
     "llm_modelo_no_disponible"),
    (openai.APITimeoutError(request=_SOLICITUD), "llm_tiempo_agotado"),
    (openai.RateLimitError("RESOURCE_EXHAUSTED", response=httpx2.Response(429, request=_SOLICITUD),
                           body=[{"error": {"code": 429, "status": "RESOURCE_EXHAUSTED"}}]), "llm_limite_solicitudes"),
])
def test_otros_fallos_del_modelo_tambien_pasan_al_respaldo(error, codigo):
    cliente = ClientePorModelo({"principal": error})
    resultado = _generar(_proveedor(cliente))
    assert resultado.modelo_usado == "respaldo-1"
    assert resultado.modelos_fallidos == [{"modelo": "principal", "codigo": codigo}]


@pytest.mark.parametrize("error, codigo", [
    (openai.AuthenticationError("bad key", response=httpx2.Response(401, request=_SOLICITUD), body=None),
     "llm_autenticacion"),
    (openai.BadRequestError("API key not valid", response=httpx2.Response(400, request=_SOLICITUD),
                            body=[{"error": {"details": [{"reason": "API_KEY_INVALID"}]}}]), "llm_autenticacion"),
    (openai.APIConnectionError(request=_SOLICITUD), "llm_conexion"),
])
def test_fallos_de_cuenta_o_conexion_no_cambian_de_modelo(error, codigo):
    cliente = ClientePorModelo({"principal": error})
    with pytest.raises(ErrorLLM) as capturado:
        _generar(_proveedor(cliente))
    assert capturado.value.codigo == codigo
    assert cliente.modelos_pedidos == ["principal"]
    assert capturado.value.modelos_fallidos == []


def test_si_todos_fallan_se_informa_el_ultimo_error_y_los_intentos():
    cliente = ClientePorModelo({m: _error_503() for m in ("principal", "respaldo-1", "respaldo-2")})
    with pytest.raises(ErrorLLM) as capturado:
        _generar(_proveedor(cliente))
    assert capturado.value.codigo == "llm_error_proveedor"
    assert cliente.modelos_pedidos == ["principal", "respaldo-1", "respaldo-2"]
    assert [f["modelo"] for f in capturado.value.modelos_fallidos] == ["principal", "respaldo-1"]


def test_sin_respaldo_el_comportamiento_no_cambia():
    cliente = ClientePorModelo({"principal": _error_503()})
    with pytest.raises(ErrorLLM) as capturado:
        _generar(_proveedor(cliente, respaldo=()))
    assert capturado.value.codigo == "llm_error_proveedor"
    assert cliente.modelos_pedidos == ["principal"]


def test_la_traza_muestra_el_modelo_que_respondio_y_el_fallo_del_principal():
    cliente = ClientePorModelo({"principal": _error_503()})
    registro = RegistroEnMemoria()
    respuesta = AgenteOpinIA(_proveedor(cliente), registro).ejecutar(
        SolicitudAgente(mensaje="Resuelve una ecuación matemática", historial=[]))
    assert respuesta.estado == "fuera_de_alcance"
    assert respuesta.traza.modalidad == "real"
    assert respuesta.traza.modelo == "respaldo-1"
    avisos = [e for e in respuesta.traza.errores if e.codigo == "llm_modelo_respaldo"]
    assert len(avisos) == 1 and "principal" in avisos[0].mensaje and "respaldo-1" in avisos[0].mensaje
    assert registro.registros[0]["modelo"] == "principal"
    assert registro.registros[0]["modelos_usados"] == ["respaldo-1"]
    assert registro.registros[0]["detalle_llamadas_llm"][0]["modelo_usado"] == "respaldo-1"


def test_si_todos_fallan_la_traza_registra_cada_intento():
    cliente = ClientePorModelo({m: _error_503() for m in ("principal", "respaldo-1", "respaldo-2")})
    respuesta = AgenteOpinIA(_proveedor(cliente), RegistroEnMemoria()).ejecutar(
        SolicitudAgente(mensaje="Resuelve una ecuación matemática", historial=[]))
    assert respuesta.estado == "error" and respuesta.traza.herramienta_ejecutada is None
    codigos = [e.codigo for e in respuesta.traza.errores]
    assert codigos == ["llm_modelo_respaldo", "llm_modelo_respaldo", "llm_error_proveedor"]
    assert respuesta.traza.modelo == "principal"


def test_estado_muestra_los_modelos_de_respaldo(monkeypatch):
    monkeypatch.setenv("LLM_PROVEEDOR", "gemini")
    monkeypatch.setenv("GEMINI_MODEL", "principal")
    monkeypatch.setenv("GEMINI_MODELOS_RESPALDO", "respaldo-1,respaldo-2")
    api_agente.limitador.reiniciar()
    estado = TestClient(app).get("/agente/estado").json()
    assert estado["modelo"] == "principal"
    assert estado["modelos_respaldo"] == ["respaldo-1", "respaldo-2"]
