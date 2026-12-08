# Instalación limpia verificada — 8 de diciembre de 2026

Objetivo: comprobar que las instrucciones del README funcionan en un clon nuevo, con un entorno virtual nuevo y sin
usar archivos de la carpeta de trabajo (sin `.env`, sin `logs/`, sin artefactos locales no versionados).

| Paso | Resultado |
|---|---|
| Origen del clon | Repositorio local `C:\proyecto Topico final` (la rama `opinia-agent` aún no está publicada), clonado en una carpeta temporal nueva |
| Rama y commit | `opinia-agent`, HEAD `ea7f74f` |
| Archivos ignorados | El clon no contiene `.env`, `.venv`, `logs/` ni `artifacts_finales_kelly_entrega/` |
| `py -3.15 -m venv .venv` | Python 3.15.2 |
| `pip install --upgrade pip` | exit 0 |
| `pip install -r requirements.txt` (sin caché) | exit 0 en 8 min 27 s; `pip check`: *No broken requirements found* |
| Versiones instaladas | fastapi 0.162.0, uvicorn 0.54.0, openai 3.66.0, spacy 3.8.18, es_core_news_sm 3.8.0, scikit-learn 1.9.1, nltk 3.10.4, pytest 9.2.0 |
| Datos de NLTK | No se necesitan: `SnowballStemmer('spanish')` funciona sin descargas |
| `pytest tests -q -rs` | **136 aprobadas, 2 omitidas** en 24,6 s |
| Pruebas JavaScript | `test_frontend.cjs`: OK · `test_frontend_agente.cjs`: OK |
| `uvicorn api.main:app --port 8020` | Inicia sin errores |
| `GET /health` | `{"estado":"activo","modelo_disponible":true}` |
| `GET /agente/estado` | `llm_configurado: false`, `modelo: null`, límites y herramientas; sin secretos |
| `POST /predecir` con la reseña de CP-01 (ejemplo PowerShell del README) | negativo 0,39118 · neutro 0,32463 · positivo 0,28419 (igual que en la carpeta de trabajo) |
| `POST /agente` sin `.env` (ejemplo PowerShell del README) | HTTP 503 «OpinIA Agent no está configurado…» |
| `GET /` y `GET /docs` | HTTP 200 |
| Servidor detenido al terminar | Sí (puerto libre) |

Las 2 pruebas omitidas son del primer parcial (`tests/test_experimentos_finales_kelly.py`) y requieren el artefacto de
reproducción `artifacts_finales_kelly_entrega/pipeline.joblib`, que nunca se versionó. Con ese archivo presente
(hash verificado contra `resultados_finales_kelly_entrega/manifest.json`) las 138 pruebas pasan: ver `pytest-final.txt`.

**Incidencia observada y no atribuible al proyecto.** Un primer intento con `curl` desde Git Bash envió los acentos
con la codificación de Windows en lugar de UTF-8 y FastAPI respondió `400 There was an error parsing the body`.
Repetido desde PowerShell con el cuerpo codificado en UTF-8 (el ejemplo del README), las respuestas fueron correctas.
El frontend usa `fetch` con JSON en UTF-8 y no se ve afectado.

No verificado: instalación en otro equipo o con otra versión de Python, y la ejecución con una clave real de OpenAI.
