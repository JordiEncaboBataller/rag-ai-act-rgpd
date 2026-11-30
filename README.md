# RAG sobre el AI Act y el RGPD

Asistente que responde preguntas sobre el Reglamento de IA (UE 2024/1689) y el RGPD (UE 2016/679),
citando reglamento y artículo. Todo el stack es gratuito y local.

Corpus: artículos y anexos de ambos reglamentos, en español, versión fijada en
`data/raw/manifest.json`. No incluye los considerandos.

> Estado: fase 1 completada (RAG básico). Medición base (2026-11-30): artículo o anexo correcto recuperado y citado en 10/11 preguntas manuales. Es una prueba de humo: «citado» solo comprueba el número, y revisando las respuestas a mano, 3 tienen errores de contenido (m03, m05, m08). Latencia media ≈22 s en CPU. Detalle en `docs/fase1-medicion-base.md` y fallos conocidos en `docs/failure-analysis.md`. Las respuestas son informativas y no constituyen asesoramiento jurídico.

## Arranque

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env

python -m ingest.download        # los HTML ya están en data/raw (EUR-Lex bloquea las descargas
                                 # por script); esto solo verifica y actualiza el manifiesto
python -m ingest.build_index     # trocea por artículo y anexo, embeddings locales, índice FAISS

ollama pull qwen2.5:3b           # LLM local
uvicorn app.main:app --reload
python eval/run_manual.py        # 10 preguntas de prueba contra la API
```

## Estructura

- `ingest/`: descarga, extracción por artículo, troceado e índice.
- `app/`: API FastAPI (`POST /ask`), recuperación, prompt y cliente del LLM.
- `eval/`: preguntas manuales (germen del conjunto de evaluación de la fase 3).
- `tests/`: pytest (`pytest` y `ruff check .`).
