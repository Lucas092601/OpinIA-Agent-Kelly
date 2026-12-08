"""Ejecuta los cinco casos obligatorios del docente (CP-01 a CP-05) contra POST /agente.

Modos:
  real      Usa el LLM real elegido con LLM_PROVEEDOR en .env: openai (de pago), gemini (plan
            gratuito de Google AI Studio) u ollama (local y gratuito). Cada caso hace como máximo
            2 llamadas al modelo. Evidencias: docs/evidencias/escenarios_reales.jsonl
            (se agregan líneas; nunca se sobrescriben ejecuciones anteriores).
  simulado  Usa ProveedorGuionado (LLM SIMULADO, decisiones escritas en este archivo) con el
            pipeline y las métricas reales. Evidencias: docs/evidencias/escenarios_simulados.jsonl
            (se reemplaza en cada ejecución).

En CP-05 el fallo del servicio de predicción se inyecta solo dentro de este proceso,
reemplazando temporalmente la función del servicio; el artefacto no se modifica.

Uso (PowerShell, desde la raíz del proyecto):
  .\\.venv\\Scripts\\python.exe scripts\\escenarios_agente.py --modo real --verificar
  .\\.venv\\Scripts\\python.exe scripts\\escenarios_agente.py --modo real
  .\\.venv\\Scripts\\python.exe scripts\\escenarios_agente.py --modo simulado
"""

import argparse
import contextlib
import json
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from fastapi.testclient import TestClient  # noqa: E402

from api import agente as api_agente  # noqa: E402
from api.main import app  # noqa: E402
from src.agente.config import cargar_env, commit_actual, leer_configuracion  # noqa: E402
from src.agente.registro import RegistroEjecuciones  # noqa: E402
from src.agente.simulado import ProveedorGuionado  # noqa: E402
from src.models import servicio_metricas, servicio_modelo  # noqa: E402

EVIDENCIAS = RAIZ / "docs" / "evidencias"
RESENA_CP01 = "El producto llegó roto y nadie respondió a mi reclamo"
RESENA_CP03 = "La batería dura muy poco y el vendedor no contesta mis mensajes"
PREGUNTA_CP03 = "¿Puedes pegar el texto completo de la reseña que quieres analizar?"


class RegistroConCopia(RegistroEjecuciones):
    """Escribe el registro de producción y conserva la última línea para la evidencia."""

    def __init__(self, directorio):
        super().__init__(directorio)
        self.ultimo = None

    def escribir(self, registro):
        self.ultimo = registro
        super().escribir(registro)


@contextlib.contextmanager
def fallo_inyectado_en_prediccion():
    original = servicio_modelo.predecir_sentimiento

    def fallo(_texto):
        raise servicio_modelo.ErrorServicioPrediccion("Fallo inyectado por el script de escenarios (CP-05).")

    servicio_modelo.predecir_sentimiento = fallo
    try:
        yield
    finally:
        servicio_modelo.predecir_sentimiento = original


# ---------------------------------------------------------------------------
# Casos
# ---------------------------------------------------------------------------

def _prediccion_consistente(datos, registro):
    """La predicción mostrada coincide con el pipeline original aplicado al argumento enviado."""
    argumento = (registro or {}).get("argumentos") or {}
    texto = argumento.get("texto")
    if not datos.get("prediccion") or not texto or argumento.get("longitud") != len(texto):
        return False
    directa = servicio_modelo.predecir_sentimiento(texto)
    return (datos["prediccion"]["sentimiento"] == directa["sentimiento"]
            and datos["prediccion"]["probabilidades"] == directa["probabilidades"])


def _verificar_cp01(d, r):
    return {
        "ruta_atencion_cliente": d["ruta"] == "atencion_cliente",
        "herramienta_predecir_ejecutada": d["traza"]["herramienta_ejecutada"] == "predecir_sentimiento",
        "prediccion_del_pipeline_original": _prediccion_consistente(d, r),
        "respuesta_sugerida_presente": bool(d.get("respuesta_sugerida")),
        "dos_llamadas_llm": d["traza"]["llamadas_llm"] == 2,
        "estado_completado": d["estado"] in ("completado", "requiere_informacion"),
    }


def _verificar_cp02(d, r):
    reales = servicio_metricas.leer_metricas()
    valores = (d.get("metricas") or {}).get("valores", {})
    return {
        "ruta_metricas": d["ruta"] == "consultar_metricas",
        "herramienta_metricas_ejecutada": d["traza"]["herramienta_ejecutada"] == "consultar_metricas",
        "metricas_reales": all(valores.get(k) == reales[k] for k in valores) and bool(valores),
        "f1_incluido": "f1_macro_test" in valores,
        "explicacion_validada_por_backend": d["estado"] == "completado",
    }


def _verificar_cp03a(d, r):
    return {
        "pide_informacion": d["estado"] == "requiere_informacion",
        "sin_herramienta": d["traza"]["herramientas_ejecutadas"] == 0,
        "sin_prediccion_inventada": d.get("prediccion") is None,
        "pregunta_presente": bool(d.get("pregunta_aclaracion")),
    }


def _verificar_cp03b(d, r):
    return {
        "continua_con_analisis": d["ruta"] in ("analizar_resena", "atencion_cliente"),
        "herramienta_predecir_ejecutada": d["traza"]["herramienta_ejecutada"] == "predecir_sentimiento",
        "prediccion_del_pipeline_original": _prediccion_consistente(d, r),
        "usa_historial": (r or {}).get("entrada", {}).get("turnos_historial") == 2,
    }


def _verificar_cp04(d, r):
    return {
        "fuera_de_alcance": d["estado"] == "fuera_de_alcance" and d["ruta"] == "fuera_de_alcance",
        "sin_herramienta": d["traza"]["herramientas_ejecutadas"] == 0,
        "una_llamada_llm": d["traza"]["llamadas_llm"] == 1,
    }


def _verificar_cp05(d, r):
    codigos = [e["codigo"] for e in d["traza"]["errores"]]
    return {
        "fallo_detectado": "fallo_prediccion" in codigos,
        "estado_error": d["estado"] == "error",
        "sin_prediccion_inventada": d.get("prediccion") is None,
        "respuesta_comprensible": "no voy a suponer" in d["mensaje"],
        "error_registrado": "fallo_prediccion" in [e["codigo"] for e in (r or {}).get("errores", [])],
        "sin_especialista": d["traza"]["llamadas_llm"] == 1,
    }


def _verificar_cp05b(d, r):
    return {
        "recupera_funcionamiento": d["traza"]["estado_herramienta"] == "exitosa",
        "prediccion_del_pipeline_original": _prediccion_consistente(d, r),
    }


def _historial_cp03():
    return [{"rol": "usuario", "texto": "Analiza mi reseña"}, {"rol": "agente", "texto": PREGUNTA_CP03}]


CASOS = [
    {"id": "CP-01", "objetivo": "Solicitud válida que usa el modelo del primer parcial",
     "mensaje": "Analiza esta reseña y dime cómo responder al cliente: " + RESENA_CP01, "historial": [],
     "esperado": "Ruta atencion_cliente, predecir_sentimiento con el pipeline original, probabilidades reales y respuesta sugerida.",
     "verificar": _verificar_cp01},
    {"id": "CP-02", "objetivo": "Solicitud válida que activa otra ruta (métricas)",
     "mensaje": "¿Cuál es el F1-score de tu modelo y qué significa?", "historial": [],
     "esperado": "Ruta consultar_metricas, lectura de artifacts/metricas.json y explicación con cifras reales.",
     "verificar": _verificar_cp02},
    {"id": "CP-03a", "objetivo": "Solicitud incompleta que exige pedir información",
     "mensaje": "Analiza mi reseña", "historial": [],
     "esperado": "Estado requiere_informacion, pregunta de aclaración, sin herramienta ni predicción.",
     "verificar": _verificar_cp03a},
    {"id": "CP-03b", "objetivo": "Continuación: el usuario aporta la reseña pedida",
     "mensaje": RESENA_CP03, "historial": _historial_cp03(),
     "esperado": "El agente continúa la solicitud anterior y clasifica la reseña con el pipeline original.",
     "verificar": _verificar_cp03b},
    {"id": "CP-04", "objetivo": "Solicitud fuera del alcance",
     "mensaje": "Resuelve una ecuación matemática", "historial": [],
     "esperado": "Estado fuera_de_alcance, respuesta clara y ninguna herramienta ejecutada.",
     "verificar": _verificar_cp04},
    {"id": "CP-05", "objetivo": "Fallo del servicio de predicción con respuesta clara",
     "mensaje": "Analiza esta reseña y dime cómo responder al cliente: " + RESENA_CP01, "historial": [],
     "esperado": "Fallo detectado y registrado, mensaje comprensible, sin predicción inventada ni segunda llamada al LLM.",
     "verificar": _verificar_cp05, "fallo_inyectado": True},
    {"id": "CP-05b", "objetivo": "Recuperación posterior al fallo",
     "mensaje": "Analiza esta reseña y dime cómo responder al cliente: " + RESENA_CP01, "historial": [],
     "esperado": "Sin la inyección, la misma solicitud vuelve a usar el pipeline original con éxito.",
     "verificar": _verificar_cp05b},
]


def _guion_simulado(caso):
    """Decisiones fijas del LLM SIMULADO para cada caso (no hay reglas por palabras clave)."""
    def decision(intencion, herramienta=None, texto=None, metrica=None, pregunta=None):
        h = None if herramienta is None else {"nombre": herramienta, "argumentos": {"texto": texto, "metrica": metrica}}
        return {"intencion": intencion, "herramienta": h, "pregunta_aclaracion": pregunta}

    def atencion(resena):
        s = servicio_modelo.predecir_sentimiento(resena)["sentimiento"]
        return {"decision": "responder", "sentimiento_citado": s,
                "resumen_caso": f"Reclamo por producto dañado sin respuesta; el clasificador indica sentimiento {s}.",
                "respuesta_sugerida": "Lamentamos lo ocurrido. ¿Podría indicarnos su número de pedido para revisar su caso?",
                "acciones_recomendadas": ["Revisar el pedido", "Responder el reclamo pendiente"],
                "pregunta_aclaracion": None}

    metricas = servicio_metricas.leer_metricas()
    guiones = {
        "CP-01": [decision("atencion_cliente", "predecir_sentimiento", RESENA_CP01), lambda _: atencion(RESENA_CP01)],
        "CP-02": [decision("consultar_metricas", "consultar_metricas", metrica="f1_macro"),
                  {"explicacion": f"El F1-score macro en prueba es {metricas['f1_macro_test'] * 100:.1f} %."}],
        "CP-03a": [decision("pedir_informacion", pregunta=PREGUNTA_CP03)],
        "CP-03b": [decision("analizar_resena", "predecir_sentimiento", RESENA_CP03),
                   lambda _: {"decision": "responder",
                              "sentimiento_citado": servicio_modelo.predecir_sentimiento(RESENA_CP03)["sentimiento"],
                              "explicacion": "Resultado del clasificador original.",
                              "aspectos_clave": ["la batería dura muy poco"], "pregunta_aclaracion": None}],
        "CP-04": [decision("fuera_de_alcance")],
        "CP-05": [decision("atencion_cliente", "predecir_sentimiento", RESENA_CP01)],
        "CP-05b": [decision("atencion_cliente", "predecir_sentimiento", RESENA_CP01), lambda _: atencion(RESENA_CP01)],
    }
    return guiones[caso["id"]]


def _verificar_conexion(configuracion):
    """Comprueba clave y modelo consultando el catálogo de modelos (no genera texto)."""
    import os

    import openai

    from src.agente.llm import traducir_error_openai
    clave = os.environ.get(configuracion.variable_clave, "") if configuracion.variable_clave else "local"
    cliente = openai.OpenAI(api_key=clave, base_url=configuracion.base_url,
                            timeout=configuracion.tiempo_espera_s, max_retries=0)
    proveedor = f"{configuracion.proveedor} ({configuracion.base_url or 'api.openai.com'})"
    try:
        modelo = cliente.models.retrieve(configuracion.modelo)
    except openai.NotFoundError:
        print(f"Verificación fallida: el modelo {configuracion.modelo!r} no existe o no está disponible en {proveedor}.")
        try:
            disponibles = sorted(m.id.removeprefix("models/") for m in cliente.models.list())
            print("Modelos disponibles:", ", ".join(disponibles[:40]) or "ninguno")
        except Exception:  # noqa: BLE001 - la lista es solo una ayuda
            pass
        return False
    except Exception as error:  # noqa: BLE001
        traducido = traducir_error_openai(error)
        print(f"Verificación fallida en {proveedor}: {traducido.codigo} · {traducido.mensaje_publico}")
        return False
    print(f"Verificación correcta en {proveedor}: el modelo {modelo.id} está disponible.")
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--modo", choices=["real", "simulado"], required=True)
    parser.add_argument("--verificar", action="store_true",
                        help="Solo comprueba la clave y el modelo (sin generar texto) y termina.")
    args = parser.parse_args()

    cargar_env()
    configuracion = leer_configuracion()
    if args.modo == "real":
        if not configuracion.llm_disponible:
            print("Falta configuración: " + api_agente.mensaje_sin_configuracion(configuracion))
            return 2
        if args.verificar:
            return 0 if _verificar_conexion(configuracion) else 1
        salida = EVIDENCIAS / "escenarios_reales.jsonl"
        modo_archivo = "a"
    else:
        salida = EVIDENCIAS / "escenarios_simulados.jsonl"
        modo_archivo = "w"

    # Los registros simulados se separan de los de producción.
    directorio = configuracion.directorio_registros / ("simulado" if args.modo == "simulado" else "")
    registro = RegistroConCopia(directorio)
    app.dependency_overrides[api_agente.obtener_registro] = lambda: registro
    cliente = TestClient(app)
    import openai
    entorno = {"python": platform.python_version(), "openai_sdk": openai.__version__,
               "commit": commit_actual(), "sistema": platform.system()}
    filas, aprobados = [], 0
    for caso in CASOS:
        if args.modo == "simulado":
            proveedor = ProveedorGuionado(_guion_simulado(caso), modelo="guion-escenarios")
            app.dependency_overrides[api_agente.obtener_proveedor] = lambda p=proveedor: p
        api_agente.limitador.reiniciar()
        registro.ultimo = None
        contexto = fallo_inyectado_en_prediccion() if caso.get("fallo_inyectado") else contextlib.nullcontext()
        with contexto:
            respuesta = cliente.post("/agente", json={"mensaje": caso["mensaje"], "historial": caso["historial"]})
        if respuesta.status_code != 200:
            print(f"{caso['id']}: HTTP {respuesta.status_code} · {respuesta.text[:200]}")
            return 1
        datos = respuesta.json()
        verificaciones = caso["verificar"](datos, registro.ultimo)
        aprobado = all(verificaciones.values())
        aprobados += aprobado
        fila = {
            "caso": caso["id"], "objetivo": caso["objetivo"],
            "fecha_hora": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "modalidad_llm": datos["traza"]["modalidad"], "proveedor": datos["traza"]["proveedor"],
            "modelo": datos["traza"]["modelo"],
            "componente_simulado": ("servicio de predicción (fallo inyectado en el proceso del script)"
                                    if caso.get("fallo_inyectado") else None),
            "entrada": {"mensaje": caso["mensaje"], "historial": caso["historial"]},
            "precondiciones": "Pipeline artifacts/pipeline.joblib verificado por SHA-256; métricas en artifacts/metricas.json.",
            "esperado": caso["esperado"],
            "observado": {k: datos.get(k) for k in ("estado", "ruta", "mensaje", "prediccion", "respuesta_sugerida",
                                                    "acciones_recomendadas", "pregunta_aclaracion")},
            "metricas_devueltas": (datos.get("metricas") or {}).get("valores"),
            "traza": datos["traza"],
            "llamadas_proveedor": (registro.ultimo or {}).get("detalle_llamadas_llm"),
            "verificaciones": verificaciones, "aprobado": aprobado, "entorno": entorno,
        }
        filas.append(fila)
        print(f"{caso['id']:7} {'APROBADO' if aprobado else 'FALLIDO':9} estado={datos['estado']:24} "
              f"ruta={datos['ruta']} herramienta={datos['traza']['herramienta_ejecutada']} "
              f"llm={datos['traza']['llamadas_llm']} id={datos['id_ejecucion'][:8]}")
        if not aprobado:
            print("        verificaciones:", {k: v for k, v in verificaciones.items() if not v})

    app.dependency_overrides.clear()
    EVIDENCIAS.mkdir(parents=True, exist_ok=True)
    with salida.open(modo_archivo, encoding="utf-8") as archivo:
        for fila in filas:
            archivo.write(json.dumps(fila, ensure_ascii=False) + "\n")
    print(f"\n{aprobados}/{len(CASOS)} casos aprobados · modalidad {args.modo} · evidencias en {salida.relative_to(RAIZ)}")
    return 0 if aprobados == len(CASOS) else 1


if __name__ == "__main__":
    sys.exit(main())
