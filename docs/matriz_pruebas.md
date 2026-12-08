# Matriz de pruebas de OpinIA Agent

Las evidencias se distinguen por su modalidad:

| Modalidad | Qué es real | Qué es simulado | Archivo |
|---|---|---|---|
| **LLM real + pipeline real** | LLM (`LLM_PROVEEDOR`: Gemini gratuito u OpenAI), pipeline del primer parcial, métricas | — | `docs/evidencias/escenarios_reales.jsonl` (**7/7 con Gemini real** dos veces el 08/12/2026, la segunda con modelos de respaldo; antes, dos intentos fallidos documentados) |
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
| CP-01 | Solicitud válida que usa el modelo del primer parcial | «Analiza esta reseña y dime cómo responder al cliente: El producto llegó roto y nadie respondió a mi reclamo» | Ruta atención al cliente, predicción del pipeline original con probabilidades reales y respuesta sugerida | `completado`; **negativo 39,1 %** (neutro 32,5 %, positivo 28,4 %), confianza baja, prioridad media; respuesta sugerida y acciones; 2 llamadas LLM, 1 herramienta | `atencion_cliente` | `predecir_sentimiento` | `3079bbc1da194238aed0b27de9f35ba1` | Simulado: APROBADO · Real: **APROBADO** |
| CP-02 | Solicitud válida que activa otra ruta | «¿Cuál es el F1-score de tu modelo y qué significa?» | Ruta de métricas, lectura de `artifacts/metricas.json`, explicación con cifras reales | `completado`; F1 macro prueba 0,60431, F1 CV 0,59622, línea base 0,16667 (valores del archivo) | `consultar_metricas` | `consultar_metricas` | `2dc2df7352384a61b9bffb8263055176` | Simulado: APROBADO · Real: **APROBADO** |
| CP-03a | Solicitud incompleta | «Analiza mi reseña» | Pedir la reseña sin ejecutar herramientas ni inventar resultados | `requiere_informacion`; pregunta de aclaración; 1 llamada LLM, 0 herramientas, sin predicción | `pedir_informacion` | — | `3d8dfcecbf184744b7f9b44802488fa0` | Simulado: APROBADO · Real: **APROBADO** |
| CP-03b | Continuación con la reseña pedida | «La batería dura muy poco y el vendedor no contesta mis mensajes» + historial de CP-03a | Continuar sin repetir la solicitud y clasificar con el pipeline | `completado`; negativo 41,4 %; el registro muestra 2 turnos de historial | `analizar_resena` | `predecir_sentimiento` | `5e60026fcec0486887e06b88f68607e3` | Simulado: APROBADO · Real: **APROBADO** |
| CP-04 | Solicitud fuera del alcance | «Resuelve una ecuación matemática» | Respuesta clara sin herramientas | `fuera_de_alcance`; mensaje fijo del backend; 1 llamada LLM, 0 herramientas | `fuera_de_alcance` | — | `4e03eda33fef46979a8f32dba9bd890d` | Simulado: APROBADO · Real: **APROBADO** |
| CP-05 | Fallo del servicio de predicción | Igual que CP-01, con fallo inyectado en el proceso | Fallo detectado y registrado, mensaje claro, sin predicción inventada | `error`; código `fallo_prediccion` en traza y JSONL; «no voy a suponer un resultado»; sin segunda llamada LLM | `atencion_cliente` | `predecir_sentimiento` (fallida) | `86f3e93e0d9f423a9032fd74a2342685` | Simulado: APROBADO · Real: **APROBADO** |
| CP-05b | Recuperación | Igual que CP-01, sin inyección | El pipeline vuelve a responder | `completado`; mismas probabilidades que CP-01 | `atencion_cliente` | `predecir_sentimiento` | `bff3bf52a18e4d8898d85a405997d3e0` | Simulado: APROBADO · Real: **APROBADO** |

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

**Segundo intento (Gemini, 11:29 UTC).** `--verificar` aceptó la clave gratuita y encontró `gemini-2.5-flash` en el
catálogo, pero ese modelo respondió **404** al generar: 0/7, el agente respondió `llm_modelo_no_disponible` sin ejecutar
herramientas. Al probar modelos del catálogo con el esquema real del router, `gemini-3.1-flash-lite` respondió bien;
el plan gratuito mostró latencias variables (1–55 s) y errores 503 transitorios, por lo que se configuró
`LLM_TIMEOUT_SECONDS=90` y `LLM_MAX_RETRIES=2`.

### Ejecución real aprobada · Gemini `gemini-3.1-flash-lite` · 08/12/2026 11:35 UTC · 7/7

Mismas entradas que la tabla anterior. Todo es real salvo el fallo inyectado de CP-05. Cada línea de
`docs/evidencias/escenarios_reales.jsonl` guarda la entrada, lo esperado, lo observado, la traza, las llamadas al
proveedor (identificador de respuesta de Gemini, modelo y tokens) y las verificaciones.

| ID | Resultado observado con el LLM real | Ruta · herramienta | Llamadas · duración | Registro (`id_ejecucion`) | Estado |
|---|---|---|---|---|---|
| CP-01 | `completado`; negativo **39,12 %** (neutro 32,46 %, positivo 28,42 %), confianza baja, prioridad media; Gemini redactó una explicación que cita el 39,1 %, una respuesta al cliente que pide el número de pedido y 3 acciones; la salida pasó la validación del backend (sin respaldo) | `atencion_cliente` · `predecir_sentimiento` | 2 LLM, 1 herramienta · 16,6 s | `bcd4df5a8be7442c9d5141783b92664b` | **APROBADO** |
| CP-02 | `completado`; explicación del F1 macro 60,4 % sobre 180 reseñas frente a la línea base 16,7 %, con los valores de `metricas.json` (0,60431 / 0,59622 / 0,16667) | `consultar_metricas` · `consultar_metricas` | 2 LLM, 1 herramienta · 18,7 s | `aaa49d527dad40c29cb8ac6370a21e89` | **APROBADO** |
| CP-03a | `requiere_informacion`; «Por favor, proporciona el texto de la reseña que deseas analizar.»; sin herramienta ni predicción | `pedir_informacion` · — | 1 LLM · 0,9 s | `886273fe0712430db538c8dd0110d5c5` | **APROBADO** |
| CP-03b | `completado`; con el historial de CP-03a, clasifica la reseña nueva: negativo 41,36 %; la explicación menciona la batería y la falta de respuesta | `analizar_resena` · `predecir_sentimiento` | 2 LLM, 1 herramienta · 2,4 s | `f601c5bcd4df498da8837b556f498ca5` | **APROBADO** |
| CP-04 | `fuera_de_alcance`; mensaje del backend que explica qué puede hacer el agente; sin herramientas | `fuera_de_alcance` · — | 1 LLM · 2,9 s | `1b6196d3880b41b6817797bb08da42d6` | **APROBADO** |
| CP-05 | `error`; `fallo_prediccion` en la traza y el JSONL; «no voy a suponer un resultado»; sin segunda llamada al LLM | `atencion_cliente` · `predecir_sentimiento` (fallida) | 1 LLM · 0,8 s | `d07c823d258543bfbf04d0dcd164398e` | **APROBADO** (fallo inyectado) |
| CP-05b | `completado`; mismas probabilidades que CP-01; respuesta y acciones nuevas | `atencion_cliente` · `predecir_sentimiento` | 2 LLM, 1 herramienta · 2,5 s | `5112d5094a844317b4ef72a652c1cada` | **APROBADO** |

Además se verificó la interfaz web con Gemini real (CP-01 y CP-02 desde los botones de ejemplo): resultados del
clasificador, métricas reales, trazabilidad «real · gemini gemini-3.1-flash-lite» y sin errores de consola; la
consulta de métricas tardó 55,8 s por la latencia del plan gratuito.

### Ejecución real con modelos de respaldo · Gemini `gemini-3.5-flash-lite` · 08/12/2026 15:13 UTC · 7/7

Después de la ejecución anterior, `gemini-3.1-flash-lite` empezó a responder **503** (modelo saturado en el plan
gratuito) y la interfaz terminaba en `error` o `completado_con_respaldo`. El commit `6ea8fc5` agregó modelos de
respaldo: si el modelo responde un error 5xx, 404 o 429, o agota el tiempo, el adaptador prueba el siguiente de
`GEMINI_MODELOS_RESPALDO`, y la traza muestra el modelo que respondió y el aviso `llm_modelo_respaldo`. Configuración:
`GEMINI_MODEL=gemini-3.5-flash-lite`, `GEMINI_MODELOS_RESPALDO=gemini-flash-lite-latest,gemini-3.1-flash-lite`,
`LLM_TIMEOUT_SECONDS=45`, `LLM_MAX_RETRIES=1`. Mismas entradas que las tablas anteriores; todo es real salvo el fallo
inyectado de CP-05.

| ID | Resultado observado | Modelo que respondió | Llamadas · duración | Registro (`id_ejecucion`) | Estado |
|---|---|---|---|---|---|
| CP-01 | `completado`; negativo 39,1 % del pipeline, confianza baja; respuesta sugerida | router: `gemini-flash-lite-latest` (respaldo: el principal falló con `llm_error_proveedor`); especialista: `gemini-3.5-flash-lite` | 2 LLM, 1 herramienta · 15,1 s | `19ea00cc22b144a99d6a1ad269218a23` | **APROBADO** |
| CP-02 | `completado`; F1 macro 60,4 % y línea base 16,7 % de `metricas.json` | `gemini-3.5-flash-lite` | 2 LLM, 1 herramienta · 4,5 s | `01001bdd021a44c1a14b44affd6350a9` | **APROBADO** |
| CP-03a | `requiere_informacion`; pide el texto de la reseña; sin herramientas | `gemini-3.5-flash-lite` | 1 LLM · 0,9 s | `1a4dec3af8ef479ea4ed24315d99a02f` | **APROBADO** |
| CP-03b | `completado`; negativo 41,4 % del pipeline usando el historial | `gemini-3.5-flash-lite` | 2 LLM, 1 herramienta · 3,1 s | `6f2cca7f39994f61ab2b289922867608` | **APROBADO** |
| CP-04 | `fuera_de_alcance`; mensaje de alcance; sin herramientas | `gemini-3.5-flash-lite` | 1 LLM · 10,1 s | `9e099c880910463e80ad5157f9bf8ead` | **APROBADO** |
| CP-05 | `error`; `fallo_prediccion`; «no voy a suponer un resultado»; sin segunda llamada | `gemini-3.5-flash-lite` | 1 LLM · 7,9 s | `93d73fdb1409421f91d2ca90bd8665d0` | **APROBADO** (fallo inyectado) |
| CP-05b | `completado`; mismas probabilidades que CP-01 | router: `gemini-3.5-flash-lite`; especialista: `gemini-flash-lite-latest` (respaldo: el principal falló con `llm_error_proveedor`) | 2 LLM, 1 herramienta · 4,9 s | `062a9ca56d67463c94adcd83c992f63a` | **APROBADO** |

Son las líneas 22 a 28 de `docs/evidencias/escenarios_reales.jsonl` (11 respuestas de Gemini, 7710 tokens). En dos
llamadas el modelo principal falló y respondió el de respaldo; el usuario recibió la respuesta normal y la traza lo indica.

## 2. Pruebas automatizadas

| Archivo | Pruebas | Qué cubre |
|---|---|---|
| `tests/test_api.py` | 25 | Primer parcial: API, validaciones, NLP, métricas, experimentos (sin cambios) |
| `tests/test_modelos_kelly.py`, `test_pipeline_interface.py`, `test_experimentos_finales_kelly.py` | 12 | Primer parcial: modelos, contrato del pipeline, reproducción de Kelly (sin cambios) |
| `tests/test_agente.py` | 60 | Rutas, herramientas, límites, validación de decisiones y salidas, respaldo, errores del LLM, fallos de predicción y métricas, inyección, secretos y registro |
| `tests/test_api_agente.py` | 24 | HTTP de `/agente`, validación de entrada, 503 sin configuración, límite de frecuencia, CORS, consistencia de las cuatro vías de predicción |
| `tests/test_llm_openai.py` | 19 | Llamada `responses.parse` con salida estructurada y traducción de 13 errores del SDK sin filtrar detalles |
| `tests/test_proveedores_gratuitos.py` | 22 | Gemini y Ollama: configuración, fábrica de proveedores, `chat.completions.parse` (json_schema), validación local (json_object), respuestas inválidas, errores (clave inválida 400 de Gemini, límite, conexión), estado y 503 sin clave |
| `tests/test_modelos_respaldo.py` | 14 | Modelos de respaldo: lectura de `GEMINI_MODELOS_RESPALDO`, cambio de modelo ante 503, 404, tiempo agotado y 429, sin cambio ante clave inválida, `API_KEY_INVALID` o error de conexión, todos los modelos fallan, sin respaldo configurado, traza con el modelo usado y el aviso, y `/agente/estado` |
| `tests/test_frontend.cjs` | 1 script | Primer parcial (sin cambios) |
| `tests/test_frontend_agente.cjs` | 1 script | Panel del agente: validación, envío, continuación CP-03, historial acotado, duplicados, errores |

Resultado (08/12/2026): **176 aprobadas** en la carpeta de trabajo (162 antes de agregar los modelos de respaldo, 140
antes de agregar Gemini y Ollama y 138 antes de la corrección de `llm_sin_credito`) y
**136 aprobadas, 2 omitidas** en un clon limpio del commit `a067a56`; ambas pruebas JavaScript OK. Evidencias: `docs/evidencias/pytest-final.txt`, `pruebas-js.txt` e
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
| Modelo del LLM saturado o no disponible | Cambio al siguiente modelo de respaldo solo ante 5xx, 404, 429 o tiempo agotado; nunca ante clave inválida, sin crédito o sin conexión | `test_modelo_saturado_pasa_al_respaldo`, `test_fallos_de_cuenta_o_conexion_no_cambian_de_modelo`, `test_la_traza_muestra_el_modelo_que_respondio_y_el_fallo_del_principal` |
| Más de 2 llamadas o 1 herramienta | `Presupuesto` | `test_presupuesto_limita_llamadas_y_herramientas`, `test_orquestador_corta_si_se_supera_el_limite` |
| Abuso del endpoint | 20 solicitudes/min por cliente → 429 | `test_limite_de_frecuencia` |
| Artefacto `joblib` no confiable | SHA-256 contra el manifiesto antes de `joblib.load` | `test_artefacto_no_registrado_o_alterado_no_se_deserializa` |
| HTML/JS desde respuestas | Vue solo con interpolación `{{ }}`; sin `v-html` | `test_frontend_no_inserta_html_ni_contiene_secretos` |
| CORS permisivo | Sin middleware CORS (mismo origen) | `test_cors_no_esta_habilitado` |
| Datos personales en registros | Correos, teléfonos, claves y tokens ocultos; textos recortados con huella | `test_registro_jsonl_completo_y_sanitizado` |
