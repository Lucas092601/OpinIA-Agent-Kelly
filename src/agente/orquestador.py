"""Orquestador de OpinIA Agent.

Flujo de una solicitud (como máximo 2 llamadas al LLM y 1 herramienta):

  1. Router (LLM, llamada 1)  -> intención + herramienta solicitada   [Patrón 7]
  2. Validación del backend   -> lista cerrada, argumentos, procedencia
  3. Herramienta real         -> pipeline original o métricas reales  [Patrón 1]
  4. Especialista (LLM, llamada 2) -> redacción con el resultado real [Patrones 7 y 1]
  5. Validación de la salida  -> o respuesta de respaldo con datos reales
  6. Registro JSONL de la ejecución
"""

import time
import uuid
from datetime import datetime, timezone

from src.agente import especialistas, router
from src.agente.config import MAX_HERRAMIENTAS, MAX_LLAMADAS_LLM, VERSION_AGENTE, commit_actual
from src.agente.esquemas import DecisionRouter, ErrorControlado, RespuestaAgente, SolicitudAgente, Traza
from src.agente.herramientas import REGISTRO_HERRAMIENTAS, ErrorHerramienta
from src.agente.llm import ErrorLLM
from src.agente.seguridad import huella, recortar, redactar


MENSAJE_FUERA_DE_ALCANCE = (
    "Esa solicitud está fuera de lo que puedo hacer. Soy OpinIA Agent y ayudo al equipo de "
    "atención al cliente con reseñas de productos: puedo analizar el sentimiento de una reseña "
    "con el modelo del proyecto, sugerir cómo responder al cliente y explicar las métricas del modelo."
)
MENSAJE_DECISION_INVALIDA = (
    "No pude procesar la solicitud de forma segura: la decisión del modelo de lenguaje no superó "
    "las validaciones del sistema y no se ejecutó ninguna herramienta. Intenta reformular el mensaje."
)


class LimiteExcedido(RuntimeError):
    pass


class Presupuesto:
    """Límite duro de llamadas por solicitud, aplicado por el backend."""

    def __init__(self, max_llm: int = MAX_LLAMADAS_LLM, max_herramientas: int = MAX_HERRAMIENTAS):
        self.max_llm = max_llm
        self.max_herramientas = max_herramientas
        self.llm = 0
        self.herramientas = 0

    def consumir_llm(self) -> None:
        if self.llm >= self.max_llm:
            raise LimiteExcedido("Se alcanzó el máximo de llamadas al modelo de lenguaje.")
        self.llm += 1

    def consumir_herramienta(self) -> None:
        if self.herramientas >= self.max_herramientas:
            raise LimiteExcedido("Se alcanzó el máximo de herramientas por solicitud.")
        self.herramientas += 1


class AgenteOpinIA:
    def __init__(self, proveedor, registro, herramientas=None):
        self.proveedor = proveedor
        self.registro = registro
        self.herramientas = herramientas or REGISTRO_HERRAMIENTAS

    # -- llamadas al LLM ---------------------------------------------------
    def _llamar_llm(self, contexto: dict, etapa: str, instrucciones: str, entrada: str, esquema):
        contexto["presupuesto"].consumir_llm()
        try:
            resultado = self.proveedor.generar(etapa=etapa, instrucciones=instrucciones,
                                               entrada=entrada, esquema=esquema)
        except ErrorLLM as error:
            self._anotar_respaldo(contexto, etapa, getattr(error, "modelos_fallidos", []), None)
            raise
        modelo_usado = getattr(resultado, "modelo_usado", None)
        self._anotar_respaldo(contexto, etapa, getattr(resultado, "modelos_fallidos", []), modelo_usado)
        if modelo_usado:
            contexto["modelos_usados"].append(modelo_usado)
        contexto["llamadas"].append({
            "etapa": etapa,
            "id_respuesta_proveedor": resultado.id_respuesta,
            "modelo_respuesta": resultado.modelo_respuesta,
            "modelo_usado": modelo_usado,
            "tokens": resultado.tokens,
        })
        return resultado.datos

    def _anotar_respaldo(self, contexto: dict, etapa: str, fallidos: list, modelo_usado: str | None) -> None:
        """Deja en la traza cada modelo que falló antes de usar uno de respaldo."""
        for fallo in fallidos:
            destino = (f"respondió el modelo de respaldo {modelo_usado}." if modelo_usado
                       else "se probó el siguiente modelo.")
            self._error(contexto, "llm_modelo_respaldo", etapa,
                        f"El modelo {fallo['modelo']} no respondió ({fallo['codigo']}); {destino}")

    # -- flujo principal ---------------------------------------------------
    def ejecutar(self, solicitud: SolicitudAgente) -> RespuestaAgente:
        inicio = time.perf_counter()
        contexto = {
            "id": uuid.uuid4().hex,
            "presupuesto": Presupuesto(),
            "llamadas": [],
            "modelos_usados": [],
            "errores": [],
            "ruta": None,
            "herramienta_solicitada": None,
            "herramienta_ejecutada": None,
            "estado_herramienta": "no_aplica",
            "argumentos": None,
            "resultado_herramienta": None,
            "decision_especialista": None,
        }
        try:
            respuesta = self._flujo(solicitud, contexto)
        except LimiteExcedido as error:
            self._error(contexto, "limite_excedido", "orquestador", str(error))
            respuesta = self._respuesta(contexto, "error", "La solicitud superó los límites de ejecución del agente.")
        respuesta.traza.duracion_ms = int((time.perf_counter() - inicio) * 1000)
        self._registrar(solicitud, contexto, respuesta)
        return respuesta

    def _flujo(self, solicitud: SolicitudAgente, contexto: dict) -> RespuestaAgente:
        # 1. Router (Patrón 7): el LLM elige la ruta y la herramienta.
        try:
            datos = self._llamar_llm(contexto, "router", router.INSTRUCCIONES_ROUTER,
                                     router.construir_entrada(solicitud), DecisionRouter)
        except ErrorLLM as error:
            self._error(contexto, error.codigo, "router", error.mensaje_publico)
            return self._respuesta(contexto, "error", error.mensaje_publico +
                                   " No se ejecutó ninguna herramienta.")

        if isinstance(datos, dict) and isinstance(datos.get("herramienta"), dict):
            contexto["herramienta_solicitada"] = str(datos["herramienta"].get("nombre"))[:60]

        # 2. Validación del backend antes de ejecutar nada.
        try:
            decision = router.validar_decision(datos, solicitud)
        except router.DecisionInvalida as error:
            self._error(contexto, error.codigo, "validacion_router", error.detalle)
            if contexto["herramienta_solicitada"]:
                contexto["estado_herramienta"] = "rechazada"
            return self._respuesta(contexto, "error", MENSAJE_DECISION_INVALIDA)

        contexto["ruta"] = decision.intencion
        if decision.intencion == "pedir_informacion":
            return self._respuesta(contexto, "requiere_informacion", decision.pregunta_aclaracion,
                                   pregunta_aclaracion=decision.pregunta_aclaracion)
        if decision.intencion == "fuera_de_alcance":
            return self._respuesta(contexto, "fuera_de_alcance", MENSAJE_FUERA_DE_ALCANCE)

        # 3. Herramienta real (Patrón 1).
        herramienta = self.herramientas[decision.herramienta]
        contexto["presupuesto"].consumir_herramienta()
        contexto["herramienta_solicitada"] = decision.herramienta
        contexto["argumentos"] = decision.argumentos.model_dump()
        try:
            resultado = herramienta.ejecutar(decision.argumentos)
        except ErrorHerramienta as error:
            contexto["estado_herramienta"] = "fallida"
            self._error(contexto, error.codigo, decision.herramienta, error.mensaje_publico)
            if error.codigo == "resena_no_clasificable":
                pregunta = "¿Puedes escribir la reseña con palabras? El texto recibido no se puede analizar."
                return self._respuesta(contexto, "requiere_informacion", pregunta, pregunta_aclaracion=pregunta)
            return self._respuesta(contexto, "error", self._mensaje_fallo_herramienta(decision.herramienta))
        contexto["herramienta_ejecutada"] = decision.herramienta
        contexto["estado_herramienta"] = "exitosa"
        contexto["resultado_herramienta"] = resultado

        # 4. Especialista (Patrón 7) con el resultado real de la herramienta.
        especialista = especialistas.ESPECIALISTAS[decision.intencion]
        estado = "completado"
        try:
            datos = self._llamar_llm(contexto, especialista.nombre, especialista.instrucciones,
                                     especialistas.construir_entrada(decision.intencion, solicitud, resultado),
                                     especialista.esquema)
            contenido = especialistas.validar_salida(decision.intencion, datos, resultado)
        except ErrorLLM as error:
            self._error(contexto, error.codigo, especialista.nombre, error.mensaje_publico)
            contenido, estado = especialistas.respaldo(decision.intencion, resultado), "completado_con_respaldo"
        except especialistas.SalidaInvalida as error:
            self._error(contexto, error.codigo, "validacion_" + especialista.nombre, str(error))
            contenido, estado = especialistas.respaldo(decision.intencion, resultado), "completado_con_respaldo"

        contexto["decision_especialista"] = contenido.decision
        if contenido.decision == "pedir_informacion" and estado == "completado":
            estado = "requiere_informacion"
        return self._respuesta(
            contexto, estado, contenido.mensaje,
            prediccion=resultado if decision.herramienta == "predecir_sentimiento" else None,
            metricas=resultado if decision.herramienta == "consultar_metricas" else None,
            respuesta_sugerida=contenido.respuesta_sugerida,
            acciones_recomendadas=contenido.acciones,
            aspectos_clave=contenido.aspectos,
            pregunta_aclaracion=contenido.pregunta,
        )

    # -- utilidades --------------------------------------------------------
    @staticmethod
    def _mensaje_fallo_herramienta(nombre: str) -> str:
        if nombre == "predecir_sentimiento":
            return ("No pude obtener la predicción del modelo de sentimientos en este momento, así que no "
                    "voy a suponer un resultado. Inténtalo de nuevo en unos minutos o revisa la reseña "
                    "manualmente.")
        return "No pude leer las métricas del modelo en este momento. Inténtalo de nuevo más tarde."

    @staticmethod
    def _error(contexto: dict, codigo: str, etapa: str, mensaje: str) -> None:
        contexto["errores"].append({"codigo": codigo, "etapa": etapa, "mensaje": mensaje})

    def _respuesta(self, contexto: dict, estado: str, mensaje: str, **extra) -> RespuestaAgente:
        traza = Traza(
            id_ejecucion=contexto["id"],
            modalidad=self.proveedor.modalidad,
            proveedor=self.proveedor.nombre,
            # El modelo que respondió de verdad (o los dos, si router y especialista usaron distintos).
            modelo=", ".join(dict.fromkeys(contexto["modelos_usados"])) or self.proveedor.modelo,
            ruta=contexto["ruta"],
            herramienta_solicitada=contexto["herramienta_solicitada"],
            herramienta_ejecutada=contexto["herramienta_ejecutada"],
            estado_herramienta=contexto["estado_herramienta"],
            llamadas_llm=contexto["presupuesto"].llm,
            herramientas_ejecutadas=contexto["presupuesto"].herramientas,
            limite_llamadas_llm=contexto["presupuesto"].max_llm,
            limite_herramientas=contexto["presupuesto"].max_herramientas,
            duracion_ms=0,
            errores=[ErrorControlado(**e) for e in contexto["errores"]],
        )
        return RespuestaAgente(id_ejecucion=contexto["id"], estado=estado, ruta=contexto["ruta"],
                               mensaje=mensaje, traza=traza, **extra)

    def _registrar(self, solicitud: SolicitudAgente, contexto: dict, respuesta: RespuestaAgente) -> None:
        argumentos = contexto["argumentos"]
        if argumentos and "texto" in argumentos:
            texto = argumentos["texto"]
            argumentos = {"texto": recortar(redactar(texto), 300),
                          "longitud": len(texto), "huella": huella(texto)}
        registro = {
            "id_ejecucion": contexto["id"],
            "fecha_hora": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "version_agente": VERSION_AGENTE,
            "commit": commit_actual(),
            "proveedor": self.proveedor.nombre,
            "modelo": self.proveedor.modelo,
            "modelos_usados": list(dict.fromkeys(contexto["modelos_usados"])),
            "modalidad": self.proveedor.modalidad,
            "entrada": {
                "mensaje": recortar(redactar(solicitud.mensaje), 500),
                "longitud": len(solicitud.mensaje),
                "huella": huella(solicitud.mensaje),
                "turnos_historial": len(solicitud.historial),
            },
            "ruta": contexto["ruta"],
            "herramienta_solicitada": contexto["herramienta_solicitada"],
            "herramienta_ejecutada": contexto["herramienta_ejecutada"],
            "estado_herramienta": contexto["estado_herramienta"],
            "argumentos": argumentos,
            "resultado_herramienta": contexto["resultado_herramienta"],
            "decision_especialista": contexto["decision_especialista"],
            "llamadas_llm": contexto["presupuesto"].llm,
            "herramientas_ejecutadas": contexto["presupuesto"].herramientas,
            "detalle_llamadas_llm": contexto["llamadas"],
            "duracion_ms": respuesta.traza.duracion_ms,
            "estado": respuesta.estado,
            "errores": contexto["errores"],
            "respuesta": {
                "mensaje": recortar(redactar(respuesta.mensaje), 600),
                "respuesta_sugerida": recortar(redactar(respuesta.respuesta_sugerida), 600),
            },
        }
        try:
            self.registro.escribir(registro)
        except OSError:
            # El registro nunca debe impedir responder; el fallo queda visible en la traza.
            respuesta.traza.errores.append(ErrorControlado(
                codigo="registro_no_disponible", etapa="registro",
                mensaje="No se pudo escribir el registro de auditoría."))
