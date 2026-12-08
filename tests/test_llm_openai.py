"""Adaptador de OpenAI probado con un cliente falso: verifica la llamada y el manejo de errores sin red."""

from types import SimpleNamespace

import httpx2
import openai
import pytest
from pydantic import BaseModel, ValidationError

from src.agente.esquemas import DecisionRouter
from src.agente.llm import ErrorLLM, ProveedorOpenAI, traducir_error_openai


SECRETO = "sk-test-SECRETO-ADAPTADOR-1234567890"
_SOLICITUD = httpx2.Request("POST", "https://api.openai.com/v1/responses")


def _respuesta(codigo):
    return httpx2.Response(codigo, request=_SOLICITUD)


class ClienteFalso:
    def __init__(self, resultado=None, error=None):
        self.argumentos = None
        self._resultado, self._error = resultado, error
        self.responses = self

    def parse(self, **argumentos):
        self.argumentos = argumentos
        if self._error:
            raise self._error
        return self._resultado


def test_llamada_usa_responses_parse_con_salida_estructurada():
    decision = DecisionRouter(intencion="fuera_de_alcance", herramienta=None, pregunta_aclaracion=None)
    resultado = SimpleNamespace(status="completed", output_parsed=decision, id="resp_prueba",
                                model="modelo-x-2026", usage=SimpleNamespace(input_tokens=120, output_tokens=30))
    cliente = ClienteFalso(resultado)
    proveedor = ProveedorOpenAI("modelo-x", max_tokens_salida=900, cliente=cliente)
    salida = proveedor.generar(etapa="router", instrucciones="INSTRUCCIONES", entrada="ENTRADA",
                               esquema=DecisionRouter)
    assert cliente.argumentos == {"model": "modelo-x", "instructions": "INSTRUCCIONES", "input": "ENTRADA",
                                  "text_format": DecisionRouter, "max_output_tokens": 900, "store": False}
    assert salida.datos == decision.model_dump(mode="json")
    assert (salida.id_respuesta, salida.modelo_respuesta) == ("resp_prueba", "modelo-x-2026")
    assert salida.tokens == {"entrada": 120, "salida": 30}


@pytest.mark.parametrize("resultado, codigo", [
    (SimpleNamespace(status="completed", output_parsed=None), "llm_sin_salida_estructurada"),
    (SimpleNamespace(status="incomplete", output_parsed=None), "llm_respuesta_incompleta"),
])
def test_respuestas_sin_decision(resultado, codigo):
    proveedor = ProveedorOpenAI("modelo-x", cliente=ClienteFalso(resultado))
    with pytest.raises(ErrorLLM) as error:
        proveedor.generar(etapa="router", instrucciones="i", entrada="e", esquema=DecisionRouter)
    assert error.value.codigo == codigo


def _validacion():
    class Modelo(BaseModel):
        x: int
    try:
        Modelo.model_validate({"x": "no"})
    except ValidationError as error:
        return error


@pytest.mark.parametrize("error, codigo", [
    (openai.AuthenticationError(f"Incorrect API key provided: {SECRETO}", response=_respuesta(401), body=None),
     "llm_autenticacion"),
    (openai.PermissionDeniedError("denegado", response=_respuesta(403), body=None), "llm_permiso"),
    (openai.NotFoundError("modelo inexistente", response=_respuesta(404), body=None), "llm_modelo_no_disponible"),
    (openai.RateLimitError("límite", response=_respuesta(429), body={"code": "rate_limit_exceeded"}),
     "llm_limite_solicitudes"),
    (openai.RateLimitError("cuota", response=_respuesta(429), body={"code": "insufficient_quota"}),
     "llm_sin_credito"),
    # Cuerpo observado en la ejecución real del 08/12/2026 con una cuenta sin saldo.
    (openai.RateLimitError("sin créditos", response=_respuesta(429),
                           body={"code": "credit_balance_exhausted", "type": "insufficient_quota"}),
     "llm_sin_credito"),
    (openai.RateLimitError("sin créditos", response=_respuesta(429), body={"code": None, "type": "insufficient_quota"}),
     "llm_sin_credito"),
    (openai.APITimeoutError(request=_SOLICITUD), "llm_tiempo_agotado"),
    (openai.APIConnectionError(request=_SOLICITUD), "llm_conexion"),
    (openai.BadRequestError("parámetro inválido", response=_respuesta(400), body=None), "llm_solicitud_rechazada"),
    (openai.InternalServerError("fallo", response=_respuesta(500), body=None), "llm_error_proveedor"),
    (_validacion(), "llm_respuesta_malformada"),
    (RuntimeError(f"inesperado {SECRETO}"), "llm_error"),
])
def test_errores_del_proveedor_se_traducen_sin_filtrar_detalles(error, codigo):
    proveedor = ProveedorOpenAI("modelo-x", cliente=ClienteFalso(error=error))
    with pytest.raises(ErrorLLM) as capturado:
        proveedor.generar(etapa="router", instrucciones="i", entrada="e", esquema=DecisionRouter)
    assert capturado.value.codigo == codigo
    assert SECRETO not in str(capturado.value)
    assert capturado.value.__cause__ is None and capturado.value.__suppress_context__


def test_traduccion_cubre_tiempo_agotado_antes_que_conexion():
    assert traducir_error_openai(openai.APITimeoutError(request=_SOLICITUD)).codigo == "llm_tiempo_agotado"


def test_proveedor_exige_clave_y_modelo(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(ValueError):
        ProveedorOpenAI("modelo-x")
    with pytest.raises(ValueError):
        ProveedorOpenAI("", cliente=ClienteFalso())


def test_repr_no_muestra_el_cliente():
    proveedor = ProveedorOpenAI("modelo-x", cliente=ClienteFalso())
    assert repr(proveedor) == "ProveedorOpenAI(modelo='modelo-x')"
