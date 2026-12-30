# RAG sobre el AI Act y el RGPD

Asistente que responde preguntas sobre el Reglamento de IA (UE 2024/1689) y el RGPD (UE 2016/679),
citando reglamento y artículo. Todo el stack es gratuito y local.

Corpus: artículos y anexos de ambos reglamentos, en español, versión fijada en
`data/raw/manifest.json`. No incluye los considerandos.

> Estado: fases 1-3a completadas (corpus verificado, rechazo por umbral, validación de citas, conjunto de evaluación con CI). Sobre 30 preguntas nuevas que no se usaron para ajustar nada: el artículo esperado está entre los 4 recuperados en el 95 %, no se rechaza ninguna pregunta válida y se rechazan 10 de 10 de las de fuera del corpus (9 por el umbral y 1 por el modelo); en una revisión manual de 20 respuestas, 12 son correctas, 6 incompletas y 2 incorrectas. Detalle y fallos conocidos en [docs/fase3-medicion.md](docs/fase3-medicion.md).

## Arranque

Windows (PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
Copy-Item .env.example .env
```

Linux / macOS:

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
```

Después, en cualquier sistema:

```bash
python -m ingest.download        # los HTML ya están en data/raw (EUR-Lex bloquea las descargas
                                 # por script); esto solo verifica y actualiza el manifiesto
python -m ingest.build_index     # trocea por artículo y anexo, embeddings locales, índice FAISS

ollama pull qwen2.5:3b           # LLM local
uvicorn app.main:app --reload
python eval/run_manual.py        # 11 preguntas de prueba contra la API
```

## API

`POST /ask` con `{"question": "..."}` devuelve:

| Campo | Significado |
| --- | --- |
| `answer` | Respuesta, o «No tengo información sobre eso.» si se rechaza |
| `sufficient_context` | `false` si se rechazó (por debajo del umbral o porque el modelo lo decidió) |
| `sources` | Solo lo que cita la respuesta, ya validado contra lo recuperado |
| `retrieved` | Todo lo recuperado, con su similitud (sirve para medir la recuperación) |
| `top_score` | Similitud del mejor trozo; si es menor que `SIMILARITY_THRESHOLD` no se llama al LLM |
| `attempts` / `generated_tokens` | Llamadas al LLM (0 si se rechazó antes) y tokens generados |
| `latency_ms` | Tiempo total |

Errores: 503 si Ollama no está disponible, 504 si no responde a tiempo, 502 si el modelo no
produce una salida válida tras `MAX_RETRIES` reintentos.

## Estructura

- `ingest/`: descarga, extracción por artículo, troceado e índice.
- `app/`: API FastAPI, recuperación, prompt, cliente del LLM y lógica de `/ask` (`service.py`).
- `eval/`: conjunto de evaluación (`dataset.jsonl`), métricas de recuperación y rechazo (`retrieval_eval.py`) y scripts de medición manual.
- `docs/`: mediciones por fase y análisis de fallos.
- `tests/`: pytest, sin Ollama ni modelo de embeddings.

## Evaluación

`eval/dataset.jsonl` tiene dos particiones: `dev` (las preguntas con las que se ha desarrollado y
calibrado el umbral) y `test` (preguntas nuevas, que no se usan para ajustar nada). Cada pregunta del
corpus lleva los artículos esperados, verificados contra el texto oficial; las de fuera del corpus
son fáciles (nada que ver) o cercanas (otra norma del mismo ámbito).

```bash
python eval/retrieval_eval.py    # hit@k, MRR, falsos rechazos y rechazos correctos; sin LLM
```

El mismo script corre en GitHub Actions (`.github/workflows/ci.yml`) y falla si las métricas bajan de
los mínimos de `eval/thresholds.json`. La parte que necesita el LLM se mide en local con la API en marcha:

```bash
python eval/run_e2e.py           # rechazo de punta a punta y citas; guarda las respuestas para revisarlas
```

Calibración del umbral y límites de la medición: [docs/fase3-calibracion.md](docs/fase3-calibracion.md).

## Desarrollo

```bash
pytest
ruff check .
ruff format --check .
```

Los valores por defecto de `app/config.py` y `.env.example` deben coincidir (hay un test que lo
comprueba): `.env` no se versiona, y el CI y los despliegues usan los valores del código.
