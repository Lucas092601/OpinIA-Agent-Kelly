# OpinIA Agent — Agente de atención al cliente sobre el clasificador de reseñas

**Informe técnico del segundo parcial · Tópicos y Programación Avanzada**
**Autora:** Kelly Lariza Mendoza Calderon · **Fecha:** diciembre de 2026

## 1. Antecedentes y versión base

En el primer parcial, Isaías David y Kelly Mendoza construyeron **OpinIA**: una API FastAPI con interfaz
Vue 3 que procesa reseñas en español (spaCy y NLTK) y las clasifica en *negativo*, *neutro* o *positivo*
con un pipeline de scikit-learn (TF-IDF y regresión logística) entrenado por Kelly.

| Dato | Valor |
|---|---|
| Repositorio base | `https://github.com/IsaiasGutierrezTeran/Proyecto_Topicos` |
| Etiqueta / commit base | `entrega-final` / `dca26d2f95e0ede66693e4cfdc168e26cdc5f25a` |
| Rama del segundo parcial | `opinia-agent` (historial original preservado) |
| Modelo del primer parcial | Regresión logística, F1 macro en prueba 0,604 (180 reseñas), línea base 0,167 |

## 2. Problema y caso de uso

Un equipo de atención al cliente recibe reseñas y reclamos y debe decidir qué tan urgente es cada uno
y cómo responder. **OpinIA Agent** recibe un mensaje en lenguaje natural y:

- clasifica la reseña con el **modelo original** y explica el resultado;
- propone una **respuesta para el cliente** y acciones internas, con una prioridad calculada por reglas del backend;
- responde preguntas sobre el **rendimiento del modelo** con las métricas reales;
- **pide información** cuando falta la reseña y continúa la conversación cuando el usuario la aporta;
- **rechaza** lo que está fuera de su dominio.

**Entradas:** `mensaje` (1–4000 caracteres) e `historial` opcional (≤ 8 turnos, ≤ 12 000 caracteres).
**Resultados verificables:** sentimiento y probabilidades devueltos por `artifacts/pipeline.joblib`,
métricas leídas de `artifacts/metricas.json`, ruta, herramienta, estado y `id_ejecucion` en la traza y en
el registro JSONL. El agente no realiza acciones comerciales: solo sugiere textos que revisa una persona.

## 3. Arquitectura

```mermaid
flowchart LR
  U["Usuario"] --> F["Frontend Vue 3<br/>frontend/index.html"]
  F -->|"POST /agente"| A["FastAPI · api/agente.py<br/>validación + límite de frecuencia"]
  F -->|"/preprocesar · /predecir · /metricas · /experimentos"| M["FastAPI · api/main.py<br/>primer parcial"]
  A --> O["Orquestador<br/>src/agente/orquestador.py"]
  O <-->|"salida estructurada<br/>máx. 2 llamadas"| L[("LLM configurable · LLM_PROVEEDOR<br/>Gemini gratuito · OpenAI · Ollama")]
  O --> H["Herramientas<br/>src/agente/herramientas.py"]
  H --> S["servicio_modelo<br/>pipeline.joblib (SHA-256)"]
  H --> SM["servicio_metricas<br/>metricas.json"]
  M --> S
  O --> R[("Registro JSONL<br/>logs/agente/ejecuciones.jsonl")]
```

`POST /predecir` y la herramienta `predecir_sentimiento` llaman a la **misma** función
`servicio_modelo.predecir_sentimiento`. Antes de deserializar el `joblib`, el servicio verifica su SHA-256
contra el valor registrado en `resultados_finales_kelly_entrega/manifest.json`.

El LLM es intercambiable con `LLM_PROVEEDOR`: **Gemini** (plan gratuito de Google AI Studio, por defecto) y
**Ollama** (local) se usan con `chat.completions.parse` de su API compatible con OpenAI; **OpenAI** (de pago), con
`responses.parse`. Los tres reciben el mismo esquema Pydantic, y el router, las herramientas, las validaciones y
el registro son los mismos. Se agregó la opción gratuita porque el enunciado exige un modelo de lenguaje, no uno de pago.
Con Gemini y Ollama se pueden indicar modelos de respaldo (`GEMINI_MODELOS_RESPALDO`, `OLLAMA_MODELOS_RESPALDO`): si el
modelo principal está saturado o no disponible, el backend prueba el siguiente y la traza indica cuál respondió.

## 4. Flujo agéntico y patrones

```mermaid
flowchart TD
  IN["Solicitud + historial"] --> VE["Validación de entrada<br/>422 si no cumple"]
  VE --> R1
  subgraph P7["Patrón 7 · Router y especialistas"]
    R1["Router LLM · llamada 1<br/>DecisionRouter"] --> VD{"Validación del backend<br/>router.validar_decision"}
    VD -->|"pedir_informacion"| PI["Pregunta de aclaración"]
    VD -->|"fuera_de_alcance"| FA["Mensaje fijo de alcance"]
    ESP["Especialista de la ruta · llamada 2<br/>analista · atención · métricas"] --> VS{"Validación de la salida<br/>especialistas.validar_salida"}
  end
  subgraph P1["Patrón 1 · Tool use"]
    T1["predecir_sentimiento<br/>pipeline original"]
    T2["consultar_metricas<br/>metricas.json"]
  end
  VD -->|"analizar_resena · atencion_cliente"| T1
  VD -->|"consultar_metricas"| T2
  VD -->|"decisión inválida"| ER["Error controlado<br/>sin herramienta"]
  T1 -->|"resultado real"| ESP
  T2 -->|"resultado real"| ESP
  T1 -->|"fallo"| EF["Error claro<br/>sin predicción ni llamada 2"]
  VS -->|"válida"| OK["Respuesta + traza"]
  VS -->|"inválida o LLM caído"| RB["Respaldo con datos reales"]
  OK & RB & PI & FA & ER & EF --> LOG[("Registro JSONL")]
  classDef p7 fill:#e8f0fe,stroke:#2563eb,color:#17243a
  classDef p1 fill:#e0f2eb,stroke:#278566,color:#17243a
  class R1,VD,ESP,VS p7
  class T1,T2 p1
```

### Secuencia de una solicitud de atención al cliente (CP-01)

```mermaid
sequenceDiagram
  actor U as Usuario
  participant F as Frontend Vue
  participant A as POST /agente
  participant O as Orquestador
  participant L as LLM (Gemini u OpenAI)
  participant H as predecir_sentimiento
  participant P as Pipeline original
  participant R as Registro JSONL
  U->>F: Reseña + "¿cómo respondo?"
  F->>A: {mensaje, historial}
  A->>A: SolicitudAgente y límite de frecuencia
  A->>O: ejecutar(solicitud)
  O->>L: Llamada 1 · router (DecisionRouter)
  L-->>O: atencion_cliente + predecir_sentimiento(texto)
  O->>O: Ruta, herramienta, argumentos y procedencia del texto
  O->>H: ArgsPredecirSentimiento
  H->>P: predict / predict_proba
  P-->>H: sentimiento y probabilidades
  H-->>O: resultado real + prioridad del backend
  O->>L: Llamada 2 · especialista de atención (SalidaAtencion)
  L-->>O: resumen, respuesta sugerida, acciones
  O->>O: Sentimiento y cifras coinciden con la herramienta (si no, respaldo)
  O->>R: Registro sanitizado
  O-->>F: RespuestaAgente + traza
  F-->>U: Clasificador, respuesta sugerida y trazabilidad
```

### Justificación de los patrones

**Patrón 1 · Tool use** (`src/agente/herramientas.py`, `router.validar_decision`, `orquestador._flujo` paso 3).
El LLM no clasifica: *solicita* `predecir_sentimiento(texto)` o `consultar_metricas(metrica)` con argumentos
estructurados. El backend busca el nombre en un catálogo cerrado de dos herramientas, valida los argumentos con
Pydantic, exige que la reseña haya sido escrita por el usuario y ejecuta la función real. El resultado
(sentimiento, probabilidades, prioridad o métricas) es la base de la respuesta: el especialista lo recibe y el
backend rechaza cualquier salida que lo contradiga. Así se cumple el requisito de usar el resultado real del
primer parcial en el flujo principal.

**Patrón 7 · Router y especialistas** (`src/agente/router.py`, `src/agente/especialistas.py`).
El router (llamada 1) identifica entre cinco intenciones. Cada ruta tiene un comportamiento distinto: el
*analista* explica la clasificación, el especialista de *atención* redacta una respuesta prudente para el
cliente, el de *métricas* explica F1, accuracy u otras cifras, y las rutas *pedir información* y *fuera de
alcance* no ejecutan herramientas. Se eligió porque el caso de uso tiene solicitudes de naturaleza distinta que
necesitan instrucciones, esquemas de salida y validaciones diferentes.

**Decisión durante la ejecución.** El LLM decide según la solicitud (router) y según el resultado de la herramienta:
el especialista puede elegir `pedir_informacion` si la confianza es baja y la reseña es ambigua.

## 5. Validaciones y límites

| Control | Dónde |
|---|---|
| Entrada: 1–4000 caracteres, no vacía, sin campos extra; historial ≤ 8 turnos y ≤ 12 000 caracteres | `esquemas.SolicitudAgente` |
| Máximo 2 llamadas al LLM y 1 herramienta por solicitud | `orquestador.Presupuesto` |
| Rutas y herramientas en listas cerradas; herramienta coherente con la ruta | `router.RUTAS`, `REGISTRO_HERRAMIENTAS` |
| La reseña enviada al clasificador debe aparecer en los mensajes del usuario | `seguridad.proviene_del_usuario` |
| La salida del especialista debe citar el mismo sentimiento y solo cifras reales | `especialistas.validar_salida` |
| Reseñas tratadas como datos: JSON con `<` y `>` escapados, instrucciones separadas | `seguridad.como_dato`, `instructions` de la API |
| 20 solicitudes por minuto y cliente; respuestas 422, 429 y 503 claras | `api/agente.py` |
| Clave solo en `.env` del backend; nunca en el frontend, la traza ni los registros | `config.py`, `llm.py`, `seguridad.redactar` |

## 6. Manejo de errores

| Situación | Comportamiento |
|---|---|
| Falta configuración del LLM | `503` con instrucciones; `/predecir` sigue disponible |
| Modelo del LLM saturado o no disponible (error 5xx, 404, 429 o tiempo agotado) | Se prueba el siguiente modelo de `GEMINI_MODELOS_RESPALDO` (hasta 3); la traza muestra el modelo que respondió y el aviso `llm_modelo_respaldo`. Con clave inválida, sin crédito o sin conexión no se cambia de modelo |
| Error del proveedor en el router (autenticación, crédito, límite, tiempo, conexión, respuesta inválida) sin modelo de respaldo que responda | Estado `error` con código controlado; no se ejecuta ninguna herramienta |
| Decisión inválida del router | Estado `error` (`decision_malformada`, `herramienta_no_corresponde`, …); no se ejecuta nada |
| Fallo del pipeline o modelo ausente o alterado | Estado `error` con `fallo_prediccion` / `modelo_no_disponible`; sin predicción ni segunda llamada |
| Reseña sin palabras analizables | Estado `requiere_informacion` |
| Error del LLM o salida inválida del especialista | `completado_con_respaldo`: texto del backend con el resultado real |
| Métricas ilegibles | Estado `error` con `fallo_metricas` |
| No se puede escribir el registro | Se responde igual y la traza muestra `registro_no_disponible` |

## 7. Matriz de los cinco casos

Detalle completo en [`docs/matriz_pruebas.md`](matriz_pruebas.md).

| Caso | Ruta / herramienta | LLM simulado + pipeline real | LLM real |
|---|---|---|---|
| CP-01 Reseña + respuesta al cliente | `atencion_cliente` / `predecir_sentimiento` | APROBADO (negativo 39,1 %) | APROBADO con Gemini (negativo 39,1 %) |
| CP-02 F1-score | `consultar_metricas` / `consultar_metricas` | APROBADO (F1 0,604) | APROBADO con Gemini (F1 60,4 %) |
| CP-03 Solicitud incompleta + continuación | `pedir_informacion` → `analizar_resena` | APROBADO | APROBADO con Gemini (negativo 41,4 %) |
| CP-04 Fuera de alcance | `fuera_de_alcance` / ninguna | APROBADO | APROBADO con Gemini |
| CP-05 Fallo de predicción + recuperación | `atencion_cliente` / fallida → exitosa | APROBADO (fallo inyectado) | APROBADO con Gemini (fallo inyectado) |

## 8. Resultados de pruebas

Comando `.\.venv\Scripts\python.exe -m pytest tests -v` (Python 3.15.2, Windows 10, 08/12/2026):

| Entorno | Resultado | Evidencia |
|---|---|---|
| Carpeta de trabajo (con el artefacto local de reproducción de Kelly) | **176 aprobadas**, 0 fallidas | [`pytest-final.txt`](evidencias/pytest-final.txt) |
| Clon y entorno nuevos del commit `a067a56`, solo archivos versionados | **136 aprobadas, 2 omitidas** (necesitan el artefacto no versionado) | [`instalacion-limpia.md`](evidencias/instalacion-limpia.md) |
| JavaScript: `test_frontend.cjs` y `test_frontend_agente.cjs` | Ambas OK | [`pruebas-js.txt`](evidencias/pruebas-js.txt) |
| Cinco casos con LLM simulado y pipeline real | 7/7 aprobados | [`escenarios_simulados.jsonl`](evidencias/escenarios_simulados.jsonl) |
| Cinco casos con Gemini real (`gemini-3.1-flash-lite`, 08/12/2026 11:35 UTC) | **7/7 aprobados** (líneas 15 a 21) | [`escenarios_reales.jsonl`](evidencias/escenarios_reales.jsonl) |
| Cinco casos con Gemini real y modelos de respaldo (`gemini-3.5-flash-lite`, 08/12/2026 15:13 UTC, commit `6ea8fc5`) | **7/7 aprobados** (líneas 22 a 28). En CP-01 (router) y CP-05b (especialista) el modelo principal falló con `llm_error_proveedor` y respondió `gemini-flash-lite-latest` | [`escenarios_reales.jsonl`](evidencias/escenarios_reales.jsonl) |
| Intentos reales anteriores, conservados | OpenAI: 0/7 por 429 «sin créditos» (líneas 1 a 7); Gemini `gemini-2.5-flash`: 0/7 por 404, el modelo no está disponible para generar (líneas 8 a 14). En ambos el agente no ejecutó herramientas | [`escenarios_reales.jsonl`](evidencias/escenarios_reales.jsonl) |

De las 176 pruebas, 139 son del agente (60 de orquestación, 24 de API, 19 del adaptador OpenAI, 22 de Gemini y Ollama y
14 de modelos de respaldo) y 37 son del
primer parcial, que siguen sin modificaciones. La interfaz se verificó en el navegador integrado con el LLM
simulado (escritorio y 375 px, sin errores de consola) y después con Gemini real: CP-01 y CP-02 desde los
botones de ejemplo, con la traza «real · gemini gemini-3.1-flash-lite» y sin errores de consola.

## 9. Limitaciones conocidas

- La ejecución real aprobada usa Gemini. Con OpenAI, la clave y el modelo están verificados, pero la cuenta no tiene
  créditos (429 `insufficient_quota`); el agente lo informa como `llm_sin_credito`.
- El plan gratuito de Gemini tiene una latencia variable (en las pruebas, de menos de 1 s a unos 56 s por solicitud) y
  algunos modelos responden 503 de forma persistente cuando están saturados. Por eso el tiempo de espera es de 45 s con
  1 reintento y se configuran modelos de respaldo; si todos fallan, el agente responde `error` (router) o
  `completado_con_respaldo` (especialista) y lo indica en la traza.
- El plan gratuito de Gemini tiene límites de uso y Google puede usar el contenido enviado para mejorar sus
  productos: por eso los casos usan reseñas de ejemplo.
- El clasificador tiene F1 macro 0,604 y recall de la clase neutra 0,367; la reseña de CP-01 obtiene solo 39,1 %.
  El agente lo advierte («confianza baja»), pero no corrige al modelo.
- La validación de cifras revisa porcentajes y fracciones; no puede verificar afirmaciones cualitativas del texto.
- El límite de frecuencia es en memoria y por proceso; el historial lo envía el navegador (no hay sesiones en el servidor).
- Vue se carga desde un CDN: la interfaz necesita internet.
- Solo se verificó Python 3.15.2. Node.js no estaba instalado: las pruebas JavaScript se ejecutaron con el Node 24 de VS Code.

## 10. Conclusiones

OpinIA Agent reutiliza el pipeline del primer parcial como herramienta y lo pone en el centro del flujo:
el modelo de lenguaje decide la ruta y redacta, pero el sentimiento y las cifras provienen siempre del
clasificador y de sus métricas. Los controles del backend (listas cerradas, procedencia del texto, validación
de salidas, límites y registro) no dependen de que el LLM obedezca el prompt. Los cinco casos se aprobaron con
el LLM simulado y con Gemini real (7/7), y la evidencia de ambas ejecuciones está en `docs/evidencias/`.

## 11. Declaración de uso de asistentes de IA

- **Desarrollo:** el código del agente, las pruebas, el script de escenarios y esta documentación del segundo
  parcial se elaboraron con asistencia de **Claude (Anthropic)** en Claude Code. Los requisitos, el alcance, las
  decisiones (trabajar sobre el primer parcial y no usar el agente del otro integrante) y la revisión final son
  responsabilidad de la estudiante.
- **Ejecución:** el agente usa un modelo de lenguaje configurable (Gemini en su plan gratuito por defecto, OpenAI u
  Ollama) como componente del sistema para enrutar y redactar.
- El trabajo del primer parcial conserva la autoría registrada en Git y en `CONTRIBUCIONES.md`.
