# Matriz de pruebas de OpinIA Agent

Las evidencias se distinguen por su modalidad:

| Modalidad | Qué es real | Qué es simulado | Archivo |
|---|---|---|---|
| **LLM real + pipeline real** | LLM (`LLM_PROVEEDOR`: Gemini gratuito u OpenAI), pipeline del primer parcial, métricas | — | `docs/evidencias/escenarios_reales.jsonl` (intento del 08/12/2026: 0/7, cuenta sin créditos) |
| **LLM real + fallo inyectado** (CP-05) | LLM real en el router | servicio de predicción (fallo inyectado en el proceso del script) | mismo archivo, campo `componente_simulado` |
| **LLM simulado + pipeline real** | pipeline, métricas, validaciones, registro | decisiones del LLM (guion fijo) | `docs/evidencias/escenarios_simulados.jsonl` |
| Pruebas automatizadas | pipeline, métricas, validaciones | LLM (guion) y, según la prueba, fallos inyectados | `tests/`, `docs/evidencias/pytest-final.txt` |

Una ejecución simulada nunca se presenta como llamada real: su traza, su registro JSONL y la interfaz
muestran `modalidad = simulado` (insignia «LLM SIMULADO»).

## 1. Casos obligatorios del docente

Precondiciones comunes: `artifacts/pipeline.joblib` con SHA-256 igual al del manifiesto de Kelly,
`artifacts/metricas.json` válido, backend en la rama `opinia-agent`.
Comando: `.\.venv\Scripts\python.exe scripts\escenarios_agente.py --modo simulado` (o `--modo real`).

| ID | Objetivo | Entrada | Resultado esperado | Resultado observado (simulado, 08/12/2026 09:16 UTC) | Ruta | Herramienta | Registro (`id_ejecucion`) | Estado |
|---|---|---|---|---|---|---|---|---|
| CP-01 | Solicitud válida que usa el modelo del primer parcial | «Analiza esta reseña y dime cómo responder al cliente: El producto llegó roto y nadie respondió a mi reclamo» | Ruta atención al cliente, predicción del pipeline original con probabilidades reales y respuesta sugerida | `completado`; **negativo 39,1 %** (neutro 32,5 %, positivo 28,4 %), confianza baja, prioridad media; respuesta sugerida y acciones; 2 llamadas LLM, 1 herramienta | `atencion_cliente` | `predecir_sentimiento` | `3079bbc1da194238aed0b27de9f35ba1` | Simulado: APROBADO · Real: PENDIENTE (sin crédito) |
| CP-02 | Solicitud válida que activa otra ruta | «¿Cuál es el F1-score de tu modelo y qué significa?» | Ruta de métricas, lectura de `artifacts/metricas.json`, explicación con cifras reales | `completado`; F1 macro prueba 0,60431, F1 CV 0,59622, línea base 0,16667 (valores del archivo) | `consultar_metricas` | `consultar_metricas` | `2dc2df7352384a61b9bffb8263055176` | Simulado: APROBADO · Real: PENDIENTE (sin crédito) |
| CP-03a | Solicitud incompleta | «Analiza mi reseña» | Pedir la reseña sin ejecutar herramientas ni inventar resultados | `requiere_informacion`; pregunta de aclaración; 1 llamada LLM, 0 herramientas, sin predicción | `pedir_informacion` | — | `3d8dfcecbf184744b7f9b44802488fa0` | Simulado: APROBADO · Real: PENDIENTE (sin crédito) |
| CP-03b | Continuación con la reseña pedida | «La batería dura muy poco y el vendedor no contesta mis mensajes» + historial de CP-03a | Continuar sin repetir la solicitud y clasificar con el pipeline | `completado`; negativo 41,4 %; el registro muestra 2 turnos de historial | `analizar_resena` | `predecir_sentimiento` | `5e60026fcec0486887e06b88f68607e3` | Simulado: APROBADO · Real: PENDIENTE (sin crédito) |
| CP-04 | Solicitud fuera del alcance | «Resuelve una ecuación matemática» | Respuesta clara sin herramientas | `fuera_de_alcance`; mensaje fijo del backend; 1 llamada LLM, 0 herramientas | `fuera_de_alcance` | — | `4e03eda33fef46979a8f32dba9bd890d` | Simulado: APROBADO · Real: PENDIENTE (sin crédito) |
| CP-05 | Fallo del servicio de predicción | Igual que CP-01, con fallo inyectado en el proceso | Fallo detectado y registrado, mensaje claro, sin predicción inventada | `error`; código `fallo_prediccion` en traza y JSONL; «no voy a suponer un resultado»; sin segunda llamada LLM | `atencion_cliente` | `predecir_sentimiento` (fallida) | `86f3e93e0d9f423a9032fd74a2342685` | Simulado: APROBADO · Real: PENDIENTE (sin crédito) |
| CP-05b | Recuperación | Igual que CP-01, sin inyección | El pipeline vuelve a responder | `completado`; mismas probabilidades que CP-01 | `atencion_cliente` | `predecir_sentimiento` | `bff3bf52a18e4d8898d85a405997d3e0` | Simulado: APROBADO · Real: PENDIENTE (sin crédito) |

Cómo se provoca el fallo de CP-05: el script reemplaza `servicio_modelo.predecir_sentimiento` por una
función que lanza `ErrorServicioPrediccion` **solo dentro de su propio proceso** y la restaura al terminar.
El artefacto del modelo no se modifica. Las pruebas automatizadas hacen lo mismo con `monkeypatch`
y prueban además el modelo ausente y un artefacto alterado.

**Intento real del 08/12/2026 (10:27 UTC).** `--modo real --verificar` confirmó la clave y el acceso a
`gpt-5.4-mini`. Los 7 casos llegaron a OpenAI, pero la primera llamada de cada uno devolvió **HTTP 429
`credit_balance_exhausted` (tipo `insufficient_quota`): la cuenta no tiene créditos**. El agente respondió
`error` sin ejecutar herramientas ni inventar resultados, y quedó registrado (0/7 aprobados en
`escenarios_reales.jsonl`). El intento reveló que ese código se presentaba como `llm_limite_solicitudes`
(«inténtalo en unos segundos»); se corrigió para clasificarlo como `llm_sin_credito` y se agregó la prueba.

**Alternativa gratuita.** El docente pide un modelo de lenguaje, no uno de pago. Por eso se agregó Gemini (plan gratuito
de Google AI Studio) y Ollama (local) mediante su API compatible con OpenAI; Gemini quedó como proveedor por defecto.

**Pendiente para aprobar en modalidad real:** configurar `GEMINI_API_KEY` (o créditos de OpenAI) y ejecutar
`.\.venv\Scripts\python.exe scripts\escenarios_agente.py --modo real`. El script agrega cada caso a
`docs/evidencias/escenarios_reales.jsonl` con la traza, el proveedor, los identificadores de respuesta del
proveedor y las verificaciones automáticas.

## 2. Pruebas automatizadas

| Archivo | Pruebas | Qué cubre |
|---|---|---|
| `tests/test_api.py` | 25 | Primer parcial: API, validaciones, NLP, métricas, experimentos (sin cambios) |
| `tests/test_modelos_kelly.py`, `test_pipeline_interface.py`, `test_experimentos_finales_kelly.py` | 12 | Primer parcial: modelos, contrato del pipeline, reproducción de Kelly (sin cambios) |
| `tests/test_agente.py` | 60 | Rutas, herramientas, límites, validación de decisiones y salidas, respaldo, errores del LLM, fallos de predicción y métricas, inyección, secretos y registro |
| `tests/test_api_agente.py` | 24 | HTTP de `/agente`, validación de entrada, 503 sin configuración, límite de frecuencia, CORS, consistencia de las cuatro vías de predicción |
| `tests/test_llm_openai.py` | 19 | Llamada `responses.parse` con salida estructurada y traducción de 13 errores del SDK sin filtrar detalles |
| `tests/test_proveedores_gratuitos.py` | 22 | Gemini y Ollama: configuración, fábrica de proveedores, `chat.completions.parse` (json_schema), validación local (json_object), respuestas inválidas, errores (clave inválida 400 de Gemini, límite, conexión), estado y 503 sin clave |
| `tests/test_frontend.cjs` | 1 script | Primer parcial (sin cambios) |
| `tests/test_frontend_agente.cjs` | 1 script | Panel del agente: validación, envío, continuación CP-03, historial acotado, duplicados, errores |

Resultado (08/12/2026): **162 aprobadas** en la carpeta de trabajo (138 antes de la corrección de `llm_sin_credito`, 140
antes de agregar Gemini y Ollama) y
**136 aprobadas, 2 omitidas** en un clon limpio del commit `ea7f74f`; ambas pruebas JavaScript OK. Evidencias: `docs/evidencias/pytest-final.txt`, `pruebas-js.txt` e
`instalacion-limpia.md`; resumen en la sección 4 de `docs/auditoria_final.md`.

## 3. Pruebas de seguridad y robustez

| Riesgo | Control en el backend | Prueba |
|---|---|---|
| Mensaje vacío, solo espacios, tipo incorrecto, > 4000 caracteres, campos extra | `SolicitudAgente` (`extra="forbid"`, límites) → 422 | `test_validacion_de_entrada` (13 casos) |
| Historial excesivo (> 8 turnos, > 12 000 caracteres, rol desconocido) | `SolicitudAgente.historial_acotado` | `test_validacion_de_entrada` |
| Herramienta inexistente (`ejecutar_comando`, `leer_archivo`) | Enumeración cerrada + `REGISTRO_HERRAMIENTAS` | `test_decisiones_invalidas_se_rechazan_sin_ejecutar`, `test_inyeccion_que_pide_herramienta_no_autorizada_es_rechazada` |
| Herramienta incompatible con la ruta | `router.RUTAS` y `rutas_permitidas` | mismas pruebas (4 casos) |
| Argumentos inválidos o cruzados | `ArgsPredecirSentimiento`, `ArgsConsultarMetricas` | `test_argumentos_de_herramienta_se_validan` |
| El LLM inventa o altera la reseña | `proviene_del_usuario`: el texto debe estar en los mensajes del usuario | caso `resena_no_proviene_del_usuario` |
| Respuesta malformada del LLM | Validación Pydantic → `decision_malformada` / `salida_malformada` | 5 casos |
| Sentimiento contradictorio o cifras inventadas | `validar_salida` compara con el resultado real → respaldo | `test_salida_invalida_del_especialista_usa_respaldo_real` (7 casos) |
| Inyección en la reseña | Reseña serializada como JSON, `<` y `>` escapados, catálogo cerrado | `test_inyeccion_se_clasifica_como_dato`, `test_no_se_pueden_cerrar_las_etiquetas_de_datos` |
| Exposición de la clave | Clave solo en el entorno; errores traducidos con `from None`; redacción en registros | `test_la_clave_nunca_aparece_en_respuestas_ni_registros`, `test_errores_del_proveedor_se_traducen_sin_filtrar_detalles`, `test_estado_no_expone_la_clave` |
| Autenticación, conexión, tiempo de espera, límite del proveedor, sin crédito | `traducir_error_openai` → códigos controlados | `test_error_del_llm_en_router` (7) y adaptador (11) |
| Más de 2 llamadas o 1 herramienta | `Presupuesto` | `test_presupuesto_limita_llamadas_y_herramientas`, `test_orquestador_corta_si_se_supera_el_limite` |
| Abuso del endpoint | 20 solicitudes/min por cliente → 429 | `test_limite_de_frecuencia` |
| Artefacto `joblib` no confiable | SHA-256 contra el manifiesto antes de `joblib.load` | `test_artefacto_no_registrado_o_alterado_no_se_deserializa` |
| HTML/JS desde respuestas | Vue solo con interpolación `{{ }}`; sin `v-html` | `test_frontend_no_inserta_html_ni_contiene_secretos` |
| CORS permisivo | Sin middleware CORS (mismo origen) | `test_cors_no_esta_habilitado` |
| Datos personales en registros | Correos, teléfonos, claves y tokens ocultos; textos recortados con huella | `test_registro_jsonl_completo_y_sanitizado` |
