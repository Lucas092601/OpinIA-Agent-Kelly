# OpinIA Agent — Agente de atención al cliente sobre el clasificador de reseñas

Segundo parcial de **Tópicos y Programación Avanzada**. OpinIA Agent es un asistente para el equipo de atención
al cliente de una tienda en línea: recibe un mensaje en español, un modelo de lenguaje decide qué hacer y el
**clasificador de sentimientos del primer parcial** aporta el resultado real. Puede analizar una reseña, proponer
una respuesta para el cliente, explicar las métricas del modelo, pedir la información que falta y rechazar
solicitudes fuera de su dominio.

| | |
|---|---|
| **Autora del segundo parcial** | Kelly Lariza Mendoza Calderon |
| **Autores del primer parcial** | Isaías David (Isaías Gutierrez Teran) y Kelly Mendoza — ver [`CONTRIBUCIONES.md`](CONTRIBUCIONES.md) y `git log` |
| **Repositorio base** | https://github.com/IsaiasGutierrezTeran/Proyecto_Topicos |
| **Versión base** | etiqueta `entrega-final` · commit `dca26d2f95e0ede66693e4cfdc168e26cdc5f25a` |
| **Repositorio individual** | https://github.com/Lucas092601/OpinIA-Agent-Kelly |
| **Rama del agente** | `opinia-agent` (el historial del primer parcial se conserva completo) |

**Tecnologías:** Python 3.15, FastAPI, Pydantic, Vue 3, scikit-learn (TF-IDF + regresión logística), spaCy,
NLTK, joblib, SDK `openai` 3.66.0 con salidas estructuradas hacia un LLM configurable: **Google Gemini
(plan gratuito, por defecto)**, OpenAI Responses API (de pago) u Ollama (local), pytest.

## Arquitectura y patrones

```mermaid
flowchart LR
  U["Usuario"] --> F["Vue 3<br/>frontend/index.html"]
  F -->|"POST /agente"| A["FastAPI<br/>api/agente.py"]
  A --> R["Router LLM<br/>llamada 1"]
  R -->|"ruta validada"| H["Herramienta<br/>predecir_sentimiento · consultar_metricas"]
  H --> P["Pipeline original<br/>artifacts/pipeline.joblib"]
  H --> M["artifacts/metricas.json"]
  H -->|"resultado real"| E["Especialista LLM<br/>llamada 2"]
  E --> V{"Validación<br/>del backend"}
  V --> F
  A --> L[("logs/agente/ejecuciones.jsonl")]
```

| Patrón | Dónde | Qué hace |
|---|---|---|
| **7 · Router y especialistas** | `src/agente/router.py`, `src/agente/especialistas.py` | El LLM elige entre `analizar_resena`, `atencion_cliente`, `consultar_metricas`, `pedir_informacion` y `fuera_de_alcance`; cada ruta tiene un especialista con instrucciones, esquema y validación propios. |
| **1 · Tool use** | `src/agente/herramientas.py`, `src/agente/orquestador.py` | El LLM solicita una herramienta de un catálogo cerrado con argumentos estructurados; el backend la valida, la ejecuta y entrega el resultado real al especialista. |

Límites por solicitud: 2 llamadas al LLM, 1 herramienta, mensaje de 4000 caracteres, historial de 8 turnos
(12 000 caracteres) y 20 solicitudes por minuto. Diagramas completos, justificación y matriz de casos en el
[informe técnico](docs/informe_final.md).

## Requisitos previos

- Windows 10/11 con PowerShell y Git.
- **Python 3.15** (instalación verificada con 3.15.2). Comprobar con `py -0p`.
- Internet para instalar dependencias, llamar al LLM y cargar Vue desde su CDN.
- Para `POST /agente`, un LLM: una clave **gratuita** de Gemini (cuenta de Google, sin tarjeta), una clave de
  OpenAI con créditos u Ollama instalado. El resto de la aplicación funciona sin LLM.
- Opcional: Node.js LTS para las pruebas JavaScript (verificadas con el Node v24 que incluye VS Code).

## Instalación

Desde PowerShell, en la carpeta donde se quiera el proyecto:

```powershell
git clone https://github.com/Lucas092601/OpinIA-Agent-Kelly.git OpinIA
```

```powershell
cd OpinIA
```

```powershell
git switch opinia-agent
```

```powershell
py -3.15 -m venv .venv
```

```powershell
.\.venv\Scripts\python.exe -m pip install --upgrade pip
```

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

`requirements.txt` instala también el modelo español de spaCy `es_core_news_sm` 3.8.0 desde el repositorio
oficial de Explosion. NLTK no necesita descargas adicionales (solo se usa el stemmer Snowball).
El agente está en la rama `opinia-agent` del repositorio individual (el repositorio original del primer
parcial no lo contiene). La secuencia completa se
verificó en un clon y un entorno nuevos: ver [`docs/evidencias/instalacion-limpia.md`](docs/evidencias/instalacion-limpia.md).

## Configuración

```powershell
Copy-Item .env.example .env
```

Elegir el LLM con `LLM_PROVEEDOR` en `.env`:

| `LLM_PROVEEDOR` | Costo | Qué completar |
|---|---|---|
| `gemini` (por defecto) | Gratis dentro de los límites del plan gratuito | `GEMINI_API_KEY` (crear en https://aistudio.google.com/apikey) y `GEMINI_MODEL`; opcional `GEMINI_MODELOS_RESPALDO` |
| `openai` | De pago, requiere créditos | `OPENAI_API_KEY` y `OPENAI_MODEL` (`gpt-5.4-mini`) |
| `ollama` | Gratis, se ejecuta en el equipo | `OLLAMA_MODEL` (modelo descargado con `ollama pull`); sin clave |

Gemini y Ollama se usan por su API compatible con OpenAI (Chat Completions); OpenAI, por la Responses API.
Si el modelo de Gemini u Ollama está saturado o no disponible (error 5xx, 404, 429 o tiempo agotado), el backend prueba
los modelos de `GEMINI_MODELOS_RESPALDO` / `OLLAMA_MODELOS_RESPALDO` (separados por comas, hasta 3) y la traza indica
cuál respondió. `.env.example` trae `gemini-3.5-flash-lite` con dos modelos de respaldo.
En el plan gratuito de Gemini, Google puede usar el contenido enviado para mejorar sus productos: usar
reseñas de ejemplo, no datos reales de clientes. `.env` está excluido de Git. La clave solo la lee el backend: no llega al navegador, no aparece en la traza
y se oculta en los registros. Para comprobar la clave y el modelo **sin generar texto**:

```powershell
.\.venv\Scripts\python.exe scripts\escenarios_agente.py --modo real --verificar
```

## Ejecución

```powershell
.\.venv\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

- Aplicación (primer parcial + OpinIA Agent): http://127.0.0.1:8000/
- Documentación interactiva de la API: http://127.0.0.1:8000/docs
- Estado del agente, sin secretos: http://127.0.0.1:8000/agente/estado

No abrir `frontend/index.html` como archivo local: la página usa las rutas del backend.

### Ejemplos de solicitudes

En la interfaz, los botones del panel cargan estos ejemplos:

```text
Analiza esta reseña y dime cómo responder al cliente: El producto llegó roto y nadie respondió a mi reclamo
¿Cuál es el F1-score de tu modelo y qué significa?
Analiza mi reseña
Resuelve una ecuación matemática
```

Desde PowerShell (con el servidor iniciado):

```powershell
$cuerpo = @{ mensaje = '¿Cuál es el F1-score de tu modelo y qué significa?' } | ConvertTo-Json; Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/agente -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($cuerpo)) | ConvertTo-Json -Depth 6
```

La respuesta incluye `estado`, `ruta`, `mensaje`, `prediccion` o `metricas` (datos reales),
`respuesta_sugerida`, `acciones_recomendadas`, `pregunta_aclaracion` y `traza` (ID de ejecución, modalidad,
modelo, ruta, herramienta solicitada y ejecutada, llamadas, duración y errores controlados).

## Pruebas

```powershell
.\.venv\Scripts\python.exe -m pytest tests -v
```

```powershell
node tests/test_frontend.cjs
```

```powershell
node tests/test_frontend_agente.cjs
```

Las pruebas Python no llaman a ningún proveedor de LLM: usan un LLM **simulado** con decisiones fijas y el pipeline y las métricas
reales. En un clon limpio se omiten 2 pruebas del primer parcial porque requieren el artefacto de reproducción
`artifacts_finales_kelly_entrega/pipeline.joblib`, que no se versiona; con ese archivo (hash registrado en
`resultados_finales_kelly_entrega/manifest.json`) también pasan.

### Cinco casos del docente

```powershell
.\.venv\Scripts\python.exe scripts\escenarios_agente.py --modo real
```

```powershell
.\.venv\Scripts\python.exe scripts\escenarios_agente.py --modo simulado
```

El modo real hace como máximo 2 llamadas al modelo por caso (7 ejecuciones) y agrega las evidencias a
`docs/evidencias/escenarios_reales.jsonl`. El modo simulado no usa internet y reescribe
`docs/evidencias/escenarios_simulados.jsonl`. CP-05 inyecta el fallo de predicción solo dentro del proceso del script.

## Demostración (2 minutos)

1. Iniciar el servidor con `.env` configurado y abrir http://127.0.0.1:8000/.
2. En el panel **OpinIA Agent**, pulsar el ejemplo de la reseña (CP-01): se ven la ruta *Atención al cliente*,
   la herramienta `predecir_sentimiento`, las probabilidades del modelo original y la respuesta sugerida.
3. Pulsar el ejemplo del F1-score (CP-02): otra ruta y otra herramienta, con las métricas reales.
4. Abrir **Trazabilidad** para mostrar el ID de ejecución, las llamadas al LLM, la herramienta y la duración.

Si falla internet o el proveedor del LLM: mostrar las ejecuciones reales aprobadas de
`docs/evidencias/escenarios_reales.jsonl` (líneas 15 a 28) y ejecutar la demostración simulada con
`.\.venv\Scripts\python.exe scripts\escenarios_agente.py --modo simulado` (después, `git restore docs/evidencias/escenarios_simulados.jsonl`).

## Evidencias y documentación

| Archivo | Contenido |
|---|---|
| [`docs/informe_final.md`](docs/informe_final.md) | Informe técnico, diagramas, patrones, matriz y declaración de uso de IA |
| [`docs/matriz_pruebas.md`](docs/matriz_pruebas.md) | Cinco casos, pruebas automatizadas y pruebas de seguridad |
| [`docs/auditoria_final.md`](docs/auditoria_final.md) | Auditoría inicial y certificación final de cumplimiento |
| `docs/evidencias/` | Resultados de pruebas, escenarios simulados y reales, instalación limpia |
| `logs/agente/ejecuciones.jsonl` | Registro de producción (local, excluido de Git); `logs/agente/simulado/` para ejecuciones simuladas |

## Limitaciones

- Los cinco casos se aprobaron dos veces con Gemini real: con `gemini-3.1-flash-lite` y con `gemini-3.5-flash-lite` más
  modelos de respaldo (7/7 cada vez, ver `docs/matriz_pruebas.md`); para repetirlos hace falta una clave propia en `.env`.
- El plan gratuito de Gemini tiene límites de solicitudes por minuto y por día que fija Google.
- El clasificador del primer parcial tiene F1 macro 0,604; algunas reseñas claras obtienen confianza baja
  (la de CP-01: negativo 39,1 %). El agente lo muestra en lugar de ocultarlo.
- La validación de cifras revisa porcentajes y fracciones, no afirmaciones cualitativas.
- El límite de frecuencia es en memoria y por proceso; el historial lo envía el navegador.
- Vue se carga desde un CDN: la interfaz necesita internet.

## Solución de errores frecuentes

| Síntoma | Causa y solución |
|---|---|
| `py -3.15` no encuentra Python | Instalar Python 3.15 desde python.org y comprobar con `py -0p`. |
| No se puede activar `.venv` por la política de ejecución | No hace falta activarlo: usar siempre `.\.venv\Scripts\python.exe`. |
| `503 · OpinIA Agent no está configurado` | El mensaje indica qué variable falta según `LLM_PROVEEDOR` (p. ej. `GEMINI_API_KEY`); completarla y reiniciar Uvicorn. |
| Traza con `llm_autenticacion` usando Gemini | La clave de AI Studio no es válida: crear otra en https://aistudio.google.com/apikey. |
| Traza con `llm_limite_solicitudes` usando Gemini | Se alcanzó el límite del plan gratuito: esperar un minuto (o al día siguiente si es el límite diario). |
| Traza con `llm_tiempo_agotado` o `llm_error_proveedor` (503) usando Gemini | El modelo está saturado en el plan gratuito. Con `GEMINI_MODELOS_RESPALDO` en `.env` el backend prueba otro modelo automáticamente (aviso `llm_modelo_respaldo` en la traza). Si todos fallan, reintentar más tarde o poner en `GEMINI_MODEL` otro modelo de la lista de `--verificar` y reiniciar Uvicorn. |
| Traza con `llm_solicitud_rechazada` usando Gemini u Ollama | El modelo rechazó el esquema: poner `LLM_FORMATO_SALIDA=json_object` en `.env` y reiniciar. |
| Traza con `llm_conexion` usando Ollama | Ollama no está en ejecución: abrir la aplicación Ollama o ejecutar `ollama serve`. |
| Traza con `llm_autenticacion` | Clave inválida o revocada: generar otra y actualizar `.env`. |
| Traza con `llm_sin_credito` | La cuenta de OpenAI no tiene créditos (429 `insufficient_quota`): agregarlos en https://platform.openai.com/settings/organization/billing y repetir. |
| Traza con `llm_modelo_no_disponible` | El modelo configurado no existe para esa cuenta: `--verificar` lista los disponibles; elegir uno y actualizar `.env`. |
| `429 · Demasiadas solicitudes` | Esperar un minuto o subir `OPINIA_LIMITE_POR_MINUTO` en `.env`. |
| «El artefacto del modelo no coincide con el registrado» | `artifacts/pipeline.joblib` fue modificado: `git restore artifacts/pipeline.joblib`. |
| Página en blanco | Sin internet (Vue por CDN) o se abrió el HTML como archivo local. |
| Puerto 8000 ocupado | Usar `--port 8001` y abrir esa dirección. |

---

## Primer parcial (versión base `entrega-final`)

Contenido original del README del primer parcial, sin cambios salvo el nivel de los títulos.

### OpinIA — Análisis de sentimientos con NLP
Proyecto Integrador — Primer Parcial de Tópicos y Programación Avanzada.
Presentación: 3 de noviembre de 2026. Entrega: 2 de noviembre, 23:59; la versión evaluada debe estar en main y marcada entrega-final.

### Integrantes y objetivo
Isaías David: NLP español, API, frontend, integración y pruebas.
Kelly Mendoza: datos, TF-IDF, entrenamiento, experimentos y evaluación.
Aportes verificables en [CONTRIBUCIONES.md](CONTRIBUCIONES.md).
El sistema ayuda a explorar reseñas de productos en español y clasificarlas en negativo, neutro o positivo. Las etiquetas se derivan de estrellas y las predicciones pueden equivocarse.

### Estado actual
Están implementados el NLP compartido, el pipeline entrenado, la API, la predicción con probabilidades y la interfaz con etapas y métricas reales. También existen el informe técnico, las contribuciones y la presentación HTML.
El PR #11 de Kelly aporta 16 configuraciones y una línea base, notebook ejecutado, análisis de errores y evidencia de regeneración. La API y el panel integran esos CSV reales. Se comprobó el flujo real en Edge, en escritorio y móvil. La instalación desde un clon limpio aún debe ensayarse; la regeneración registrada por Kelly no se atribuye a una ejecución nueva en esta máquina.

### Arquitectura
Vue 3 → FastAPI → pipeline joblib (AdaptadorNLP compartido → TF-IDF → clasificador).
La vista NLP invoca /preprocesar y la clasificación /predecir; ambos usan el mismo módulo lingüístico. No se entrena desde la API.
Las métricas se consultan de artifacts/metricas.json y GET /experimentos convierte resultados/comparacion_modelos.csv a JSON. El frontend no fija cifras de modelos anteriores ni necesita instalar pandas para servir el CSV.

### Requisitos y versiones verificadas
Windows/PowerShell, Python 3.13.14 y Node.js para la prueba JavaScript.
Frontend Vue 3.5.13 desde un CDN: requiere conexión a internet.
Dependencias directas observadas fijadas en requirements-isaias.txt, complementario de requirements-kelly.txt; no se modificó el archivo de Kelly.
spaCy 3.8.18 requiere además el paquete de idioma es_core_news_sm 3.8.0. No basta instalar spaCy sin su modelo.
FastAPI 0.162.0, Uvicorn 0.54.0, scikit-learn 1.9.1, NLTK 3.10.4 y demás versiones en el archivo.

### Instalación desde cero: límite de verificación
Se debe obtener el repositorio, crear un entorno virtual .venv con Python compatible, instalar las dependencias y el modelo español. **No se ha ensayado una instalación limpia.**
Para respetar la verificación, no se ofrece una receta no ejecutada como garantizada: quedan pendientes la creación limpia del entorno, la descarga del modelo español y la resolución desde un índice de paquetes.
La comprobación ejecutada en el entorno existente fue:
~~~powershell
.\.venv\Scripts\python.exe -B -m pip install --no-index --disable-pip-version-check -r requirements-isaias.txt
~~~
Todas las dependencias declaradas estaban ya satisfechas. --no-index verifica el entorno/caché local; no instala desde internet en una máquina vacía. Un archivo de versiones directas tampoco es un lock completo de transitivas.

### Datos y entrenamiento reproducible
Fuente y condiciones en docs/metadata_dataset.json y [resultados experimentales de Kelly](docs/resultados_experimentales.md). La muestra tiene 600 train y 180 test, balanceada por sentimiento, sin vacíos ni coincidencias textuales detectadas. Las condiciones originales están documentadas; sigue pendiente revisar la distribución de los CSV históricos ya versionados.

Kelly registró la ejecución desde crudos con revisión inmutable c379a6705fec24a2493fa68e011692605f44e119:
~~~powershell
.\.venv\Scripts\python.exe -m src.models.reproducir_kelly --revision c379a6705fec24a2493fa68e011692605f44e119 --run-id finales_kelly_entrega
~~~
Este comando fue ejecutado por Kelly, según el manifiesto entregado; no se volvió a ejecutar en esta integración. Conserva artifacts/ de producción y escribe resultados/modelos aislados. Para repetir debe elegirse un run-id nuevo que empiece por finales_kelly; no sobrescribir una ejecución previa.
requirements-reproducibles-kelly.txt registra el entorno completo de Kelly (Python 3.15.2) y la URL del modelo español. Esta máquina usa Python 3.13.14 y requirements-isaias.txt: las pruebas de integración pasan, pero eso no demuestra identidad de entornos ni instalación limpia.
La primera descarga requiere internet. Los modelos experimentales y textos completos quedan locales; dos pruebas se omiten aquí porque ese modelo aislado no se versionó.

Entregables: resultados/comparacion_modelos.csv, resultados_finales_kelly_entrega/, docs/resultados_experimentales.md y notebooks/eda_kelly.ipynb con seis celdas ejecutadas. Se preservan los scripts de Kelly, el pipeline productivo y las métricas.

### Ejecutar backend y frontend
Desde la raíz del proyecto con el entorno ya preparado:
~~~powershell
.\.venv\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8000
~~~
Mantener la terminal abierta. No abrir frontend/index.html como archivo local: sus peticiones usan rutas del backend.
- Aplicación: http://127.0.0.1:8000/
- Swagger/API: http://127.0.0.1:8000/docs
- Esquema: http://127.0.0.1:8000/openapi.json
- Salud: http://127.0.0.1:8000/health
- Métricas: http://127.0.0.1:8000/metricas
- Comparaciones: http://127.0.0.1:8000/experimentos

Si el navegador muestra conexión rechazada, revisar la terminal y confirmar que Uvicorn esté iniciado. El servicio de salud informa existencia del archivo del modelo, no valida su integridad.

### Uso y API
Ingresar entre 3 y 5000 caracteres. Los tres ejemplos solo rellenan el campo; no fuerzan sentimientos.
POST /preprocesar y POST /predecir reciben JSON {"texto":"No me gustaron los productos."}.
El primero devuelve las etapas NLP; el segundo sentimiento y probabilidades. GET /metricas devuelve el JSON real. GET /experimentos devuelve fuente y experimentos, con modelo, NLP, n-gramas, hiperparámetro, media/desviación y los tres folds. Si el CSV falta, está vacío o contiene datos inválidos, responde 503 sin bloquear las métricas. GET / sirve Vue.
Entradas inválidas → 422; modelo ausente → 503. Documentación con ejemplos, salidas y límites en [informe técnico](docs/informe_tecnico.md#15-api-y-frontend).
El resultado visual distingue sentimientos y presenta todas las probabilidades, sin convertirlas en garantías.

### Pruebas verificadas
~~~powershell
.\.venv\Scripts\python.exe -m pytest tests/ -v
node --test tests/test_frontend.cjs
git diff --check
~~~
Python cubre API, validaciones, adaptador NLP, contrato del pipeline y clasificación. JavaScript ejecuta el setup con Vue/fetch simulados y métricas del JSON vigente; no sustituye una prueba visual de navegador.
Resultado de esta integración: 35 pruebas Python aprobadas, 2 omitidas por falta del modelo experimental aislado y 1 advertencia Starlette/httpx; prueba JavaScript aprobada. En Edge real se verificaron predicción, seis etapas NLP, cuatro indicadores y tablas de 3, 4 y 17 resultados, sin excepciones JavaScript ni desbordamiento horizontal de la página en 1440 y 390 píxeles. Las tablas móviles se desplazan dentro de su contenedor. El registro de Kelly contiene 17 aprobadas en su entorno: es evidencia distinta, no una ejecución nueva aquí.

### Estructura
~~~text
api/                  FastAPI, validación y carga del modelo
frontend/             Vue 3, CSS y panel de métricas
src/nlp/              Procesamiento lingüístico de Isaías
src/models/           Preparación, EDA y entrenamiento de Kelly
data/processed/       Muestras train/test
artifacts/            Pipeline y métricas actuales
notebooks/            Notebook de Kelly
tests/                Pruebas Python y JavaScript
docs/                 Metadatos, informe, experimentos y presentación
resultados/           CSV comparativo servido por la API
resultados_finales_kelly_entrega/  Evidencia reproducible de Kelly
CONTRIBUCIONES.md      Evidencias individuales
requirements-isaias.txt / requirements-kelly.txt / requirements-reproducibles-kelly.txt
~~~

### Defensa y pendientes
[Presentación HTML](docs/presentacion.html): 12 diapositivas con notas de exposición grupal (~10 min) y guiones individuales (~3 min cada uno). Abrir en el navegador; avanzar con flechas o botones. Imprimir/Guardar como PDF desde el navegador para exportar; no se requiere instalar una herramienta de diapositivas.
El panel incluye un botón Consultar comparaciones: muestra la mejor configuración por familia y una comparación controlada de stemming/lematización y n-gramas, manteniendo fijos modelo y parámetro del ganador. Permite desplegar los 17 experimentos y sus folds. Puntajes de CV y test se identifican por separado; la desviación se expresa en puntos porcentuales.
Pendientes reales: ensayo de instalación desde un clon limpio, preparación de la defensa, comprobación docente y decisión sobre la distribución de los CSV históricos según sus condiciones. Los experimentos y el EDA ya están entregados.
El documento oficial es README.md; se consolidó la documentación de las antiguas rutas README.md y Readme.md para evitar su colisión en Windows. q es una captura accidental de diff, conservada sin seguimiento.
Confirmar autorización docente para dos integrantes y su acceso al repositorio. Docker y nube son opcionales.

### Trabajo colaborativo y entrega
main representa la versión estable; se usan ramas por funcionalidad y PR revisados por el compañero. Se conservan feature/nlp-isaias y feature/modelos-kelly como trazabilidad histórica.
Cada integrante registra trabajo desde su cuenta; no compartir cuentas, alterar autores ni reescribir el historial. La publicación de esta integración en main fue solicitada expresamente por Isaías; eso no equivale a una revisión del compañero.
La versión de entrega se identifica con entrega-final sobre el commit publicado en main. Antes de la defensa debe ensayarse un clon de esa etiqueta; la existencia del tag no certifica por sí sola todos los criterios de la rúbrica.

### Referencias y uso de IA
- [MARC, publicación original](https://aclanthology.org/2020.emnlp-main.369/)
- [Fuente utilizada](https://huggingface.co/datasets/mteb/amazon_reviews_multi)
- [Registro y condiciones originales](https://registry.opendata.aws/amazon-reviews-ml/)
- [spaCy](https://spacy.io/), [NLTK](https://www.nltk.org/), [scikit-learn](https://scikit-learn.org/), [FastAPI](https://fastapi.tiangolo.com/), [Vue](https://vuejs.org/)
Repositorio: https://github.com/IsaiasGutierrezTeran/Proyecto_Topicos
Se utilizó ChatGPT/Codex para orientación, código asistido, depuración, pruebas, auditoría y documentación. Los integrantes deben revisar, explicar y modificar lo incorporado. No se atribuyen a la IA verificaciones no ejecutadas.
