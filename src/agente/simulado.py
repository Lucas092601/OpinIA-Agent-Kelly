"""Proveedor de lenguaje SIMULADO.

Devuelve, en orden, decisiones escritas de antemano por las pruebas o por el
script de escenarios en modo simulado. No llama a ningún servicio externo, no
decide nada por sí mismo y todas sus ejecuciones quedan registradas con
modalidad "simulado". La API nunca lo utiliza.
"""

from pydantic import BaseModel

from src.agente.llm import ErrorLLM, ResultadoLLM


class ProveedorGuionado:
    nombre = "simulado"
    modalidad = "simulado"

    def __init__(self, respuestas: list, modelo: str = "guion-de-pruebas"):
        self.modelo = modelo
        self._respuestas = list(respuestas)
        self.llamadas: list[dict] = []

    def generar(self, *, etapa: str, instrucciones: str, entrada: str,
                esquema: type[BaseModel]) -> ResultadoLLM:
        self.llamadas.append({"etapa": etapa, "instrucciones": instrucciones,
                              "entrada": entrada, "esquema": esquema.__name__})
        if not self._respuestas:
            raise ErrorLLM("llm_sin_guion", "El guion simulado no tiene más respuestas.")
        respuesta = self._respuestas.pop(0)
        if isinstance(respuesta, Exception):
            raise respuesta
        if callable(respuesta):
            respuesta = respuesta(entrada)
        return ResultadoLLM(datos=respuesta, id_respuesta=None, modelo_respuesta=self.modelo)
