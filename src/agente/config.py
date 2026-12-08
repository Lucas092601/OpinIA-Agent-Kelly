"""Configuración de OpinIA Agent mediante variables de entorno.

La clave de OpenAI se lee solo de OPENAI_API_KEY (entorno o archivo .env del
backend). Nunca se guarda en esta configuración, no se registra y no se envía
al frontend.
"""

import os
from dataclasses import dataclass
from pathlib import Path


RAIZ = Path(__file__).resolve().parents[2]
VERSION_AGENTE = "1.0.0"
MAX_LLAMADAS_LLM = 2
MAX_HERRAMIENTAS = 1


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


def _entero(nombre: str, defecto: int, minimo: int, maximo: int) -> int:
    try:
        valor = int(os.environ.get(nombre, defecto))
    except ValueError:
        return defecto
    return min(max(valor, minimo), maximo)


def _decimal(nombre: str, defecto: float, minimo: float, maximo: float) -> float:
    try:
        valor = float(os.environ.get(nombre, defecto))
    except ValueError:
        return defecto
    return min(max(valor, minimo), maximo)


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

    @property
    def llm_disponible(self) -> bool:
        return self.clave_configurada and bool(self.modelo)


def leer_configuracion() -> ConfiguracionAgente:
    directorio = Path(os.environ.get("OPINIA_LOG_DIR") or RAIZ / "logs" / "agente")
    if not directorio.is_absolute():
        directorio = RAIZ / directorio
    return ConfiguracionAgente(
        proveedor="openai",
        modelo=(os.environ.get("OPENAI_MODEL") or "").strip() or None,
        clave_configurada=bool((os.environ.get("OPENAI_API_KEY") or "").strip()),
        tiempo_espera_s=_decimal("OPENAI_TIMEOUT_SECONDS", 30.0, 5.0, 120.0),
        reintentos=_entero("OPENAI_MAX_RETRIES", 1, 0, 3),
        max_tokens_salida=_entero("OPENAI_MAX_OUTPUT_TOKENS", 1200, 300, 4000),
        limite_por_minuto=_entero("OPINIA_LIMITE_POR_MINUTO", 20, 1, 600),
        directorio_registros=directorio,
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
