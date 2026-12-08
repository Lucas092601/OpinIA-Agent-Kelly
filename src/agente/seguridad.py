"""Controles de seguridad aplicados por el backend, independientes del prompt."""

import hashlib
import json
import re


_PATRONES_SENSIBLES = [
    (re.compile(r"sk-[A-Za-z0-9_\-]{8,}"), "[clave-oculta]"),
    (re.compile(r"(?i)bearer\s+[A-Za-z0-9._\-]{8,}"), "[token-oculto]"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "[correo-oculto]"),
    (re.compile(r"(?<!\w)\+?\d[\d \-]{6,}\d(?!\w)"), "[numero-oculto]"),
]

_NUMERO_PORCENTAJE = re.compile(r"(\d{1,3}(?:[.,]\d+)?)\s*%")
_NUMERO_FRACCION = re.compile(r"(?<![\d.,])0[.,](\d{2,4})(?![\d%])")


def redactar(texto: str) -> str:
    """Oculta claves, tokens, correos y números largos antes de registrar texto."""
    if not isinstance(texto, str):
        return texto
    for patron, reemplazo in _PATRONES_SENSIBLES:
        texto = patron.sub(reemplazo, texto)
    return texto


def recortar(texto: str | None, limite: int = 300) -> str | None:
    if texto is None:
        return None
    return texto if len(texto) <= limite else texto[:limite] + "…"


def huella(texto: str) -> str:
    """Huella corta para relacionar entradas sin almacenarlas completas."""
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()[:16]


def normalizar(texto: str) -> str:
    return " ".join(texto.split()).casefold()


def proviene_del_usuario(fragmento: str, fuentes: list[str]) -> bool:
    """El texto que el LLM pide clasificar debe estar escrito por el usuario.

    Impide que el modelo de lenguaje invente o modifique una reseña antes de
    enviarla al clasificador.
    """
    objetivo = normalizar(fragmento).strip("\"'«»“” ")
    if len(objetivo) < 3:
        return False
    return any(objetivo in normalizar(fuente) for fuente in fuentes)


def como_dato(valor) -> str:
    """Serializa contenido del usuario como JSON sin permitir cerrar etiquetas."""
    return (
        json.dumps(valor, ensure_ascii=False, indent=1)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
    )


def cifras_citadas(texto: str) -> list[float]:
    """Cifras porcentuales citadas en un texto, expresadas en puntos porcentuales."""
    cifras = [float(n.replace(",", ".")) for n in _NUMERO_PORCENTAJE.findall(texto)]
    cifras += [float("0." + n) * 100 for n in _NUMERO_FRACCION.findall(texto)]
    return cifras


def cifras_permitidas(texto: str, permitidas: list[float], tolerancia: float = 0.51) -> bool:
    """Toda cifra citada debe corresponder a un valor real (admite redondeo a entero)."""
    referencia = list(permitidas) + [0.0, 50.0, 100.0]
    return all(
        any(abs(cifra - valor) <= tolerancia for valor in referencia)
        for cifra in cifras_citadas(texto)
    )
