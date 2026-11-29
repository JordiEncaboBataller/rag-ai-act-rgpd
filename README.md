# RAG sobre el AI Act y el RGPD

Asistente que responde preguntas sobre el Reglamento de IA (UE 2024/1689) y el RGPD (UE 2016/679),
citando reglamento y artículo. Todo el stack es gratuito y local.

> Estado: fase 1 (RAG básico). Las respuestas son informativas y no constituyen asesoramiento jurídico.

## Arranque

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env

python -m ingest.download        # textos oficiales de EUR-Lex + manifiesto (versión y fecha)
python -m ingest.build_index     # trocea por artículo, embeddings locales, índice FAISS

ollama pull qwen2.5:3b           # LLM local
uvicorn app.main:app --reload
python eval/run_manual.py        # 10 preguntas de prueba contra la API
```

## Estructura

- `ingest/`: descarga, extracción por artículo, troceado e índice.
- `app/`: API FastAPI (`POST /ask`), recuperación, prompt y cliente del LLM.
- `eval/`: preguntas manuales (germen del conjunto de evaluación de la fase 3).
- `tests/`: pytest (`pytest` y `ruff check .`).
