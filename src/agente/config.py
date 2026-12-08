"""Configuración de OpinIA Agent mediante variables de entorno.

LLM_PROVEEDOR elige el modelo de lenguaje:
  openai  OpenAI Responses API (de pago): OPENAI_API_KEY y OPENAI_MODEL.
  gemini  Google Gemini, plan gratuito de AI Studio, por su API compatible con OpenAI:
          GEMINI_API_KEY y GEMINI_MODEL.
  ollama  Modelo local y gratuito servido por Ollama: OLLAMA_MODEL (sin clave).

GEMINI_MODELOS_RESPALDO y OLLAMA_MODELOS_RESPALDO (opcionales) son listas separadas
por comas: si el modelo principal está saturado (HTTP 5xx), no existe, agota el
tiempo o el límite de solicitudes, el adaptador prueba el siguiente modelo.

Las claves se leen solo del entorno o del archivo .env del backend. Nunca se
guardan en esta configuración, no se registran y no se envían al frontend.
"""

import os
from dataclasses import dataclass
from pathlib import Path


RAIZ = Path(__file__).resolve().parents[2]
VERSION_AGENTE = "1.0.0"
MAX_LLAMADAS_LLM = 2
MAX_HERRAMIENTAS = 1

# api: "responses" (Responses API de OpenAI) o "chat" (Chat Completions compatible con OpenAI).
PROVEEDORES = {
    "openai": {"clave": "OPENAI_API_KEY", "modelo": "OPENAI_MODEL", "base_url": None, "api": "responses",
               "respaldo": None},
    "gemini": {"clave": "GEMINI_API_KEY", "modelo": "GEMINI_MODEL",
               "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/", "api": "chat",
               "respaldo": "GEMINI_MODELOS_RESPALDO"},
    "ollama": {"clave": None, "modelo": "OLLAMA_MODEL", "base_url": "http://localhost:11434/v1/", "api": "chat",
               "respaldo": "OLLAMA_MODELOS_RESPALDO"},
}
FORMATOS_SALIDA = ("json_schema", "json_object")
MAX_MODELOS_RESPALDO = 3


def cargar_env(ruta: Path = RAIZ / ".env") -> None:
    """Carga pares CLAVE=valor de .env sin sobrescribir variables ya definidas."""
    if not ruta.is_file():
        return
    for linea in ruta.read_text(encoding="utf-8-sig").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, valor = linea.split("=", 1)
        clave = clave.removeprefix("export ").strip()
        valor = valor.strip().strip('"').strip("'")
        if clave and valor and clave not in os.environ:
            os.environ[clave] = valor


def _variable(*nombres: str) -> str | None:
    """Primer valor no vacío entre los nombres dados (los genéricos LLM_* antes que los OPENAI_*)."""
    for nombre in nombres:
        valor = (os.environ.get(nombre) or "").strip()
        if valor:
            return valor
    return None


def _entero(nombres: tuple[str, ...], defecto: int, minimo: int, maximo: int) -> int:
    try:
        valor = int(_variable(*nombres) or defecto)
    except ValueError:
        return defecto
    return min(max(valor, minimo), maximo)


def _decimal(nombres: tuple[str, ...], defecto: float, minimo: float, maximo: float) -> float:
    try:
        valor = float(_variable(*nombres) or defecto)
    except ValueError:
        return defecto
    return min(max(valor, minimo), maximo)


def _lista_modelos(variable: str | None, principal: str | None) -> tuple[str, ...]:
    """Modelos de respaldo sin vacíos, sin repetir y sin el modelo principal (máximo 3)."""
    if not variable:
        return ()
    modelos: list[str] = []
    for nombre in (_variable(variable) or "").split(","):
        nombre = nombre.strip()
        if nombre and nombre != principal and nombre not in modelos:
            modelos.append(nombre)
    return tuple(modelos[:MAX_MODELOS_RESPALDO])


@dataclass(frozen=True)
class ConfiguracionAgente:
    proveedor: str
    modelo: str | None
    clave_configurada: bool
    tiempo_espera_s: float
    reintentos: int
    max_tokens_salida: int
    limite_por_minuto: int
    directorio_registros: Path
    api: str = "responses"
    base_url: str | None = None
    variable_clave: str | None = "OPENAI_API_KEY"
    variable_modelo: str = "OPENAI_MODEL"
    formato_salida: str = "json_schema"
    modelos_respaldo: tuple[str, ...] = ()

    @property
    def proveedor_valido(self) -> bool:
        return self.proveedor in PROVEEDORES

    @property
    def llm_disponible(self) -> bool:
        return self.proveedor_valido and self.clave_configurada and bool(self.modelo)


def leer_configuracion() -> ConfiguracionAgente:
    directorio = Path(os.environ.get("OPINIA_LOG_DIR") or RAIZ / "logs" / "agente")
    if not directorio.is_absolute():
        directorio = RAIZ / directorio
    proveedor = (_variable("LLM_PROVEEDOR") or "openai").lower()
    preset = PROVEEDORES.get(proveedor, {"clave": None, "modelo": "LLM_MODEL", "base_url": None, "api": "chat",
                                         "respaldo": None})
    variable_clave = preset["clave"]
    base_url = preset["base_url"]
    if proveedor == "ollama":
        base_url = _variable("OLLAMA_BASE_URL") or base_url
    formato = (_variable("LLM_FORMATO_SALIDA") or "json_schema").lower()
    modelo = _variable(preset["modelo"])
    return ConfiguracionAgente(
        proveedor=proveedor,
        modelo=modelo,
        # Ollama corre en el equipo local y no usa clave.
        clave_configurada=True if variable_clave is None else bool(_variable(variable_clave)),
        tiempo_espera_s=_decimal(("LLM_TIMEOUT_SECONDS", "OPENAI_TIMEOUT_SECONDS"), 30.0, 5.0, 300.0),
        reintentos=_entero(("LLM_MAX_RETRIES", "OPENAI_MAX_RETRIES"), 1, 0, 3),
        max_tokens_salida=_entero(("LLM_MAX_OUTPUT_TOKENS", "OPENAI_MAX_OUTPUT_TOKENS"), 1200, 300, 8000),
        limite_por_minuto=_entero(("OPINIA_LIMITE_POR_MINUTO",), 20, 1, 600),
        directorio_registros=directorio,
        api=preset["api"],
        base_url=base_url,
        variable_clave=variable_clave,
        variable_modelo=preset["modelo"],
        formato_salida=formato if formato in FORMATOS_SALIDA else "json_schema",
        modelos_respaldo=_lista_modelos(preset.get("respaldo"), modelo),
    )


def commit_actual() -> str | None:
    """Commit del repositorio leído de .git sin ejecutar procesos externos."""
    git = RAIZ / ".git"
    try:
        cabecera = (git / "HEAD").read_text(encoding="utf-8").strip()
        if not cabecera.startswith("ref: "):
            return cabecera[:12]
        referencia = cabecera[5:]
        archivo = git / referencia
        if archivo.is_file():
            return archivo.read_text(encoding="utf-8").strip()[:12]
        for linea in (git / "packed-refs").read_text(encoding="utf-8").splitlines():
            if linea.endswith(" " + referencia):
                return linea.split()[0][:12]
    except OSError:
        return None
    return None
