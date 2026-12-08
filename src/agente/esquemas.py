"""Esquemas de datos de OpinIA Agent.

Hay tres grupos de modelos:
1. Solicitud y respuesta de la API POST /agente (validación de la entrada del usuario).
2. Salidas estructuradas que se piden al modelo de lenguaje (Structured Outputs).
   Son compatibles con el modo estricto: todos los campos obligatorios, sin
   valores por defecto y con enumeraciones cerradas.
3. Argumentos de las herramientas, con las restricciones que aplica el backend.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


LIMITE_MENSAJE = 4000
LIMITE_TURNOS_HISTORIAL = 8
LIMITE_CARACTERES_HISTORIAL = 12000

Intencion = Literal[
    "analizar_resena",
    "atencion_cliente",
    "consultar_metricas",
    "pedir_informacion",
    "fuera_de_alcance",
]
NombreHerramienta = Literal["predecir_sentimiento", "consultar_metricas"]
MetricaConsultable = Literal[
    "resumen",
    "f1_macro",
    "accuracy",
    "precision_macro",
    "recall_macro",
    "por_clase",
    "matriz_confusion",
]
Sentimiento = Literal["negativo", "neutro", "positivo"]
EstadoEjecucion = Literal[
    "completado",
    "completado_con_respaldo",
    "requiere_informacion",
    "fuera_de_alcance",
    "error",
]


# ---------------------------------------------------------------------------
# 1. API
# ---------------------------------------------------------------------------

class TurnoHistorial(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rol: Literal["usuario", "agente"]
    texto: str = Field(min_length=1, max_length=LIMITE_MENSAJE)


class SolicitudAgente(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mensaje: str = Field(min_length=1, max_length=LIMITE_MENSAJE)
    historial: list[TurnoHistorial] = Field(default_factory=list, max_length=LIMITE_TURNOS_HISTORIAL)

    @field_validator("mensaje")
    @classmethod
    def mensaje_con_contenido(cls, valor: str) -> str:
        if not valor.strip():
            raise ValueError("El mensaje no puede estar vacío.")
        return valor

    @model_validator(mode="after")
    def historial_acotado(self):
        total = sum(len(turno.texto) for turno in self.historial)
        if total > LIMITE_CARACTERES_HISTORIAL:
            raise ValueError("El historial de la conversación es demasiado extenso.")
        return self


class ErrorControlado(BaseModel):
    codigo: str
    etapa: str
    mensaje: str


class Traza(BaseModel):
    id_ejecucion: str
    modalidad: Literal["real", "simulado"]
    proveedor: str
    modelo: str | None
    ruta: str | None
    herramienta_solicitada: str | None
    herramienta_ejecutada: str | None
    estado_herramienta: Literal["no_aplica", "exitosa", "fallida", "rechazada"]
    llamadas_llm: int
    herramientas_ejecutadas: int
    limite_llamadas_llm: int
    limite_herramientas: int
    duracion_ms: int
    errores: list[ErrorControlado]


class RespuestaAgente(BaseModel):
    id_ejecucion: str
    estado: EstadoEjecucion
    ruta: str | None
    mensaje: str
    prediccion: dict | None = None
    metricas: dict | None = None
    respuesta_sugerida: str | None = None
    acciones_recomendadas: list[str] = Field(default_factory=list)
    aspectos_clave: list[str] = Field(default_factory=list)
    pregunta_aclaracion: str | None = None
    traza: Traza


# ---------------------------------------------------------------------------
# 2. Salidas estructuradas del modelo de lenguaje
# ---------------------------------------------------------------------------

class ArgumentosSolicitados(BaseModel):
    model_config = ConfigDict(extra="forbid")

    texto: str | None
    metrica: MetricaConsultable | None


class SolicitudHerramienta(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nombre: NombreHerramienta
    argumentos: ArgumentosSolicitados


class DecisionRouter(BaseModel):
    """Decisión del router: intención y, si corresponde, una herramienta."""
    model_config = ConfigDict(extra="forbid")

    intencion: Intencion
    herramienta: SolicitudHerramienta | None
    pregunta_aclaracion: str | None


class SalidaAnalisis(BaseModel):
    """Especialista de análisis de reseñas."""
    model_config = ConfigDict(extra="forbid")

    decision: Literal["responder", "pedir_informacion"]
    sentimiento_citado: Sentimiento
    explicacion: str
    aspectos_clave: list[str]
    pregunta_aclaracion: str | None


class SalidaAtencion(BaseModel):
    """Especialista de atención al cliente."""
    model_config = ConfigDict(extra="forbid")

    decision: Literal["responder", "pedir_informacion"]
    sentimiento_citado: Sentimiento
    resumen_caso: str
    respuesta_sugerida: str
    acciones_recomendadas: list[str]
    pregunta_aclaracion: str | None


class SalidaMetricas(BaseModel):
    """Especialista de métricas del modelo."""
    model_config = ConfigDict(extra="forbid")

    explicacion: str


# ---------------------------------------------------------------------------
# 3. Argumentos de herramientas validados por el backend
# ---------------------------------------------------------------------------

class ArgsPredecirSentimiento(BaseModel):
    model_config = ConfigDict(extra="forbid")

    texto: str = Field(min_length=3, max_length=5000)

    @field_validator("texto")
    @classmethod
    def texto_con_contenido(cls, valor: str) -> str:
        if len(valor.strip()) < 3:
            raise ValueError("La reseña debe tener al menos 3 caracteres.")
        return valor.strip()


class ArgsConsultarMetricas(BaseModel):
    model_config = ConfigDict(extra="forbid")

    metrica: MetricaConsultable = "resumen"
