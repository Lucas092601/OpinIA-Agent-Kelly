# Auditoría de OpinIA Agent — segundo parcial de Kelly Mendoza

Fecha: 8 de diciembre de 2026 · Rama: `opinia-agent` · Base: etiqueta `entrega-final` (`dca26d2f95e0ede66693e4cfdc168e26cdc5f25a`).

Este documento tiene dos partes: la auditoría inicial (estado encontrado antes de modificar nada)
y la certificación final de cumplimiento (al final del archivo). Todo lo marcado como verificado
se comprobó con comandos ejecutados en esta máquina; lo que no se pudo comprobar se indica.

## 1. Estado local encontrado (Fase 1)

| Verificación | Resultado observado | Evidencia |
|---|---|---|
| Directorio indicado `C:\proycto2topicos` | **No existe** en el equipo. | `ls /c/` |
| Rama `opinia-agent` | No existía ni en local ni en los remotos consultados. | `git branch -a`, `git ls-remote` |
| Repositorio `Examen2Topicos` | Pertenece al otro integrante (Isaías) y contiene su agente. Por instrucción de Kelly **no se reutilizó su código**; la copia temporal usada para listar su historial se borró. El 08/12/2026, a pedido de Kelly, se consultó solo la configuración de proveedor de ese agente (`README.md`, `.env.example`, `src/agente/llm.py`) para saber si usaba un LLM gratuito: usa la API de pago de OpenAI. No se copió código y la copia se borró. | Decisión registrada en esta auditoría |
| Repositorio del primer parcial | `https://github.com/IsaiasGutierrezTeran/Proyecto_Topicos.git`, clonado en `C:\proyecto Topico final`. | `git clone` |
| Etiqueta `entrega-final` | Existe y apunta a `dca26d2`. | `git rev-parse entrega-final^{commit}` |
| Commit base y ascendencia | La rama `opinia-agent` se creó desde `entrega-final`; al iniciar, `HEAD = dca26d2`. | `git switch -c opinia-agent entrega-final` |
| Autores del historial base | Isaias David (14), IsaiasGutierrezTeran (8), Lucas092601 (5), Kelly Mendoza (3). Se conservan sin cambios. | `git shortlog -sn dca26d2` |
| Remotos | `upstream` = Proyecto_Topicos (original). `origin` **sin configurar**: falta la URL del repositorio individual de Kelly. | `git remote -v` |
| `upstream/main` | Tiene 3 commits posteriores a la base (PR #12, documentación de Kelly). No forman parte de la versión evaluada `entrega-final`. | `git log entrega-final..upstream/main` |
| Python | Solo Python 3.15.2 instalado. | `py -0p` |
| Node.js | **No instalado.** Las pruebas JavaScript se ejecutaron con el runtime Node v24.22.1 incluido en VS Code (`ELECTRON_RUN_AS_NODE=1`). | `node --version`, `Code.exe -e process.version` |
| Entorno virtual | No existía en el clon. Se creó `.venv` con Python 3.15.2 y dependencias desde PyPI. | `py -3.15 -m venv .venv` |
| Pipeline original | `artifacts/pipeline.joblib` presente; SHA-256 `41f39dfb…6fa9`, igual al registrado por Kelly en `resultados_finales_kelly_entrega/manifest.json`. | `sha256sum` |
| Clave de OpenAI | No hay `OPENAI_API_KEY` en el entorno ni archivo `.env`. | Comprobación de presencia, sin leer valores |
| Pruebas de la base | **35 aprobadas, 2 omitidas**; prueba JavaScript aprobada (08/12/2026 04:58 −04:00). | `pytest tests -q -rs` |

### Archivos de la lista de revisión que no existían en la base

`api/agente.py`, `src/agente/*.py`, `tests/test_agente.py`, `docs/auditoria_final.md`, `docs/informe_final.md`,
`docs/matriz_pruebas.md`, `docs/guion_defensa.md`, `.env.example`. El agente de Kelly **no estaba implementado**:
se construyó en este trabajo sobre la base del primer parcial. Las cifras citadas en el pedido
(43 aprobadas, 9 pruebas del agente) no corresponden a este repositorio y no se pudieron verificar;
se reemplazan por los resultados reales de la sección 4.

## 2. Matriz inicial de cumplimiento

| # | Requisito del docente | Estado inicial | Archivo / función | Problema detectado | Corrección | Prioridad |
|---|---|---|---|---|---|---|
| R1 | Caso de uso: tarea, entrada y resultado verificable | PENDIENTE | — | No existía agente | Caso de uso de atención al cliente sobre reseñas | Alta |
| R2 | Acceso al agente desde la aplicación web | PENDIENTE | `frontend/index.html` | Sin panel de agente | Panel OpinIA Agent con trazabilidad | Alta |
| R3 | Servicio original como herramienta, resultado real en el flujo | PARCIAL | `src/models/servicio_modelo.py`, `api/main.py:predecir` | Dos cargadores del modelo (API y servicio); `joblib` sin verificación de integridad | Servicio único con SHA-256; herramienta `predecir_sentimiento` | Alta |
| R4 | LLM decide pedir información, ejecutar operación o responder | PENDIENTE | — | Sin integración LLM | Router y especialistas con Structured Outputs | Alta |
| R5 | Validar entradas y acotar herramientas | PARCIAL | `api/main.py:EntradaTexto` | Solo existía validación de `/predecir` | Esquemas cerrados, 2 llamadas LLM y 1 herramienta como máximo | Alta |
| R6 | Registrar ruta, herramientas, resultados y errores | PENDIENTE | — | Sin registros | JSONL sanitizado por ejecución | Alta |
| R7 | Al menos dos patrones en un caso de uso | PENDIENTE | — | — | Tool use (1) + Router y especialistas (7) | Alta |
| R8 | Cinco casos reproducibles con evidencia | PENDIENTE | — | — | `scripts/escenarios_agente.py`, `docs/matriz_pruebas.md` | Alta |
| R9 | Repositorio individual con versión base, autoría e instrucciones | PARCIAL | `README.md` | Sin `origin` individual; `requirements-isaias.txt` incluye `es-core-news-sm==3.8.0`, que no está en PyPI | `requirements.txt` con la URL oficial del modelo; instrucciones verificadas | Alta |
| R10 | Informe breve con diagrama, patrones, matriz y declaración de IA | PENDIENTE | `docs/` | — | `docs/informe_final.md` | Media |
| R11 | Defensa de dos minutos | PENDIENTE | — | — | `docs/guion_defensa.md` | Media |
| S1 | `.env` excluido y plantilla versionable | PARCIAL | `.gitignore` | La regla `.env.*` también excluía `.env.example` | Excepción `!.env.example` | Media |
| S2 | CORS | COMPLETO | `api/main.py` | Sin middleware CORS (mismo origen). Se mantiene. | Prueba que lo confirma | Baja |
| S3 | Pruebas omitidas | NO VERIFICABLE | `tests/test_experimentos_finales_kelly.py` | Requieren `artifacts_finales_kelly_entrega/pipeline.joblib`, excluido de Git por diseño | Verificadas con el artefacto local de Kelly (hash igual al manifiesto) | Baja |

## 3. Correcciones realizadas

| Commit | Cambio |
|---|---|
| `96135bb` | Servicio de predicción único que verifica el SHA-256 del artefacto contra el manifiesto de Kelly antes de deserializarlo, y valida clases y probabilidades; lectura validada de métricas. |
| `2a258ab` | Paquete `src/agente/`: router, especialistas, herramientas, proveedor OpenAI, seguridad, límites, respaldo y registro JSONL. |
| `d668771` | `POST /agente`, `GET /agente/estado`, límite de frecuencia, `/predecir` sobre el servicio compartido, `.env.example`, exclusión de `logs/` y `!.env.example`. |
| `efd2e8a` | Panel OpinIA Agent en la interfaz Vue con conversación, resultados reales y trazabilidad. |
| `90bc22b` | Pruebas del agente, de la API, del adaptador OpenAI y del frontend. |
| `ea7f74f` | Script de los cinco escenarios (real y simulado), `requirements.txt` y evidencia simulada. |
| `f25fec6` | La falta de créditos de OpenAI (429 `credit_balance_exhausted`) se informa como `llm_sin_credito`. |
| `b95907a` | LLM gratuito: `LLM_PROVEEDOR` = `gemini` (plan gratuito, por defecto), `openai` u `ollama`; adaptador Chat Completions con el mismo esquema y validación. |

Las funciones del primer parcial (`/health`, `/preprocesar`, `/predecir`, `/metricas`, `/experimentos` y su interfaz)
se conservan y sus pruebas originales siguen pasando sin modificaciones.

## 4. Resultados de las pruebas (08/12/2026)

| Verificación | Resultado | Evidencia |
|---|---|---|
| `pytest tests -v -rs` en la carpeta de trabajo | **162 aprobadas, 0 fallidas, 0 omitidas** (incluye las 2 pruebas que requieren el artefacto local de Kelly) | `docs/evidencias/pytest-final.txt` |
| `pytest tests -q -rs` en un clon y entorno nuevos (commit `ea7f74f`) | **136 aprobadas, 2 omitidas** (mismas 2 pruebas; el artefacto no se versiona) | `docs/evidencias/instalacion-limpia.md` |
| Pruebas JavaScript del primer parcial y del agente | Ambas OK | `docs/evidencias/pruebas-js.txt` |
| Cinco casos con LLM simulado y pipeline real (`--modo simulado`) | 7/7 aprobados (CP-03 y CP-05 tienen dos pasos) | `docs/evidencias/escenarios_simulados.jsonl` |
| Cinco casos con OpenAI real (`--modo real`) | **0/7.** Clave y modelo verificados (`--verificar`); cada caso recibió 429 `credit_balance_exhausted` / `insufficient_quota` (cuenta sin créditos) en la primera llamada. El agente respondió `error`, sin herramientas. | `docs/evidencias/escenarios_reales.jsonl` |
| Consistencia de las cuatro vías de predicción | Mismo sentimiento y probabilidades en `/predecir`, el servicio, la herramienta y el agente | `test_consistencia_de_las_cuatro_vias` |
| Interfaz | Verificada en el navegador integrado (escritorio y 375 px) con el LLM simulado, sin errores de consola | Sesión de QA del 08/12/2026 |
| Instalación desde cero con las instrucciones del README | Correcta en un entorno nuevo (Python 3.15.2, 8 min 27 s de instalación) | `docs/evidencias/instalacion-limpia.md` |
| Diagramas Mermaid (README e informe) | 4 de 4 se analizan y renderizan con Mermaid 11 | Verificación en el navegador integrado |

De las 162 pruebas, 125 son nuevas del agente (2 agregadas tras el intento real y 22 para Gemini y Ollama); las 37 del primer parcial no se modificaron.

**Corrección derivada del intento real.** OpenAI devolvió `code=credit_balance_exhausted` con
`type=insufficient_quota`, y el adaptador solo reconocía `code=insufficient_quota`: mostraba «límite de
solicitudes, inténtalo en unos segundos». Ahora `traducir_error_openai` revisa también `type` y los códigos de
saldo (`CODIGOS_SIN_CREDITO`) y responde `llm_sin_credito`. Lo cubren 2 casos nuevos en `tests/test_llm_openai.py`
y se comprobó con una llamada real mínima rechazada (sin tokens generados).

## 5. Auditoría Git y de secretos (Fase 15)

| Verificación | Resultado |
|---|---|
| Rama actual | `opinia-agent` |
| `upstream` | `https://github.com/IsaiasGutierrezTeran/Proyecto_Topicos.git` (repositorio original) |
| `origin` | `https://github.com/Lucas092601/OpinIA-Agent-Kelly.git` (repositorio individual creado vacío el 08/12/2026) |
| Etiqueta `entrega-final` | Se conserva y apunta a `dca26d2f95e0ede66693e4cfdc168e26cdc5f25a`, ancestro de `HEAD` |
| Historial base | Isaias David (14), IsaiasGutierrezTeran (8), Lucas092601 (5), Kelly Mendoza (3): sin cambios |
| Commits nuevos | Todos de Kelly Mendoza con fechas reales y la línea `Co-Authored-By: Claude Sonnet 5.5`; ningún commit anterior fue reescrito |
| Credenciales versionadas | Ninguna. Se revisaron el árbol de trabajo y los 39 commits de todas las ramas con patrones de claves de OpenAI, AWS, GitHub, Slack, Google, llaves privadas, tokens *bearer* y asignaciones de secretos. Las únicas coincidencias son constantes ficticias `sk-test-SECRETO-…` de las pruebas que comprueban que una clave nunca aparece en respuestas ni registros. |
| Archivos excluidos | `.env`, `.venv/`, `logs/`, `artifacts_finales_kelly*/` y cachés están ignorados; solo se versiona `.env.example` (sin valores) |
| Publicación | El 08/12/2026 la estudiante publicó `opinia-agent` y `entrega-final` en https://github.com/Lucas092601/OpinIA-Agent-Kelly. En GitHub, `opinia-agent` es la rama predeterminada y coincide con el commit local; `entrega-final` apunta a `dca26d2`. |
| Clonación desde GitHub | Clon nuevo: rama `opinia-agent`, 46 commits (30 de la base + 16 de Kelly), autores originales intactos, sin `.env`, `.venv` ni `logs/`, SHA-256 del pipeline igual al manifiesto; `pytest`: **160 aprobadas, 2 omitidas** (necesitan el artefacto no versionado) |

## 6. Certificación final de cumplimiento (Fase 18)

Estados: **COMPLETO** (evidencia suficiente y verificada), **PARCIAL** (implementado, falta una verificación o
componente), **PENDIENTE** (no implementado o no cumple), **NO VERIFICABLE** (sin acceso o evidencia suficiente).

| # | Requisito | Estado | Archivo y función | Evidencia | Resultado de prueba | Trabajo pendiente |
|---|---|---|---|---|---|---|
| R1 | Caso de uso con entrada y resultado verificable | COMPLETO | `src/agente/orquestador.py` `AgenteOpinIA.ejecutar` | CP-01 (negativo 39,1 % del pipeline), traza e `id_ejecucion` | 7/7 escenarios simulados; 60 pruebas del agente | — |
| R2 | Acceso al agente desde la aplicación web | COMPLETO | `frontend/index.html` `enviarAgente`; `api/agente.py` `POST /agente` | Panel probado en el navegador; prueba JS del agente | JS OK; 24 pruebas de API | Repetir en la demostración con LLM real |
| R3 | Servicio de predicción original como herramienta y resultado real en el flujo | COMPLETO | `src/agente/herramientas.py` `predecir_sentimiento`; `src/models/servicio_modelo.py` | Cuatro vías con resultado idéntico; el especialista no puede contradecirlo | `test_consistencia_de_las_cuatro_vias`, CP-01, CP-05 | — |
| R4 | El LLM decide en ejecución: pedir información, ejecutar una operación o responder | **PARCIAL** | `src/agente/router.py`, `src/agente/llm.py` (`ProveedorOpenAI`, `ProveedorChatCompatible`) | Lógica de decisión y adaptadores probados con LLM y SDK simulados; con OpenAI real, autenticación y modelo verificados y 7 solicitudes rechazadas por falta de créditos | 41 pruebas de adaptadores; simulado 7/7; real 0/7 (sin crédito) | **Configurar `GEMINI_API_KEY` (gratis) y repetir `--modo real`** |
| R5 | Validación de entradas y herramientas acotadas | COMPLETO | `src/agente/esquemas.py`; `orquestador.Presupuesto`; `router.validar_decision` | 13 casos 422, 16 decisiones inválidas, presupuesto 2 + 1, 429 | Pruebas aprobadas | — |
| R6 | Registro de ruta, herramientas, resultados y errores | COMPLETO | `src/agente/registro.py`; `orquestador._registrar` | JSONL sanitizado por ejecución; traza en la respuesta | `test_registro_jsonl_completo_y_sanitizado`, fallo de escritura | — |
| R7 | Al menos dos patrones agénticos | **PARCIAL** | Tool use: `herramientas.py`; Router y especialistas: `router.py`, `especialistas.py` | Ambos patrones implementados y ejercitados en los cinco casos | Simulado 7/7 | Demostrarlos con el LLM real |
| R8 | Cinco casos reproducibles con evidencia | **PARCIAL** | `scripts/escenarios_agente.py`; `docs/matriz_pruebas.md` | `escenarios_simulados.jsonl` (7/7) | Simulado APROBADO; real 0/7 por falta de créditos | Repetir `--modo real` con Gemini gratuito |
| R9 | Repositorio individual con versión base, historial de autoría e instrucciones | COMPLETO | `README.md`, `requirements.txt`, `.env.example` | Publicado en https://github.com/Lucas092601/OpinIA-Agent-Kelly (rama `opinia-agent` y etiqueta `entrega-final`); historial conservado; instalación limpia verificada | 136/2 en clon limpio; 160/2 en clon desde GitHub | Volver a publicar (`git push`) tras agregar la evidencia real |
| R10 | Informe breve: diagrama, patrones, matriz y declaración de IA | **PARCIAL** | `docs/informe_final.md` | 20 puntos pedidos cubiertos; 3 diagramas Mermaid verificados | — | Actualizar la columna «LLM real» tras ejecutar los casos |
| R11 | Defensa de dos minutos | **PARCIAL** | `docs/guion_defensa.md` | Guion de 60–75 s, preguntas y plan alternativo | — | Ensayo de la estudiante y demostración con clave configurada |
| S1 | `.env` excluido y plantilla versionable | COMPLETO | `.gitignore`, `.env.example` | `git check-ignore`; prueba de `.env.example` | Aprobada | — |
| S2 | Seguridad: inyección, secretos, CORS, frecuencia, artefacto confiable | COMPLETO | `seguridad.py`, `servicio_modelo.verificar_integridad`, `api/agente.py` | Matriz de seguridad de `docs/matriz_pruebas.md` | Pruebas aprobadas; escaneo de secretos limpio | Ejecutar CP con inyección también con el LLM real (opcional) |
| S3 | Pruebas del primer parcial que dependen del artefacto local | COMPLETO | `tests/test_experimentos_finales_kelly.py` | Artefacto con SHA-256 igual al manifiesto | 7/7 con el artefacto; omitidas en clon limpio por diseño | — |

**Conclusión:** el agente está implementado, probado, documentado y publicado (R9). La entrega **no está lista**
hasta cerrar el pendiente que requiere a la estudiante: crear la clave gratuita de Gemini, ponerla en
`GEMINI_API_KEY`, repetir la ejecución real de los cinco casos (R4, R7, R8, R10) y volver a publicar.
