# Medición base de la fase 1

Fecha: 2026-11-30. Conjunto: 11 preguntas manuales (`eval/manual_questions.jsonl`).
Es una prueba de humo, no una métrica fiable: con 11 preguntas, un solo fallo mueve casi 10 puntos.

| Métrica | Sin anexos (10 preguntas) | Con anexos (11 preguntas) |
| --- | --- | --- |
| Artículo o anexo esperado entre las fuentes recuperadas | 9/10 | 10/11 |
| Esperado citado en la respuesta | 9/10 | 10/11 |
| Latencia media por pregunta | ≈21 s (15-29 s) | ≈22 s (13-34 s) |
| Respuestas con errores de contenido (revisión manual) | por confirmar | 3: m03, m05, m08 |

La primera pregunta tardó 34 s porque incluye la carga del modelo; sin ella, la media es ≈21 s.

Configuración: qwen2.5:3b en Ollama (100 % CPU, contexto 4096), multilingual-e5-small,
trozos de hasta 1.800 caracteres, índice FAISS exacto con 461 trozos (artículos de ambos
reglamentos y los 13 anexos del AI Act), top 4, máximo 250 tokens de respuesta.
Textos: AI Act (Reglamento UE 2024/1689) y RGPD (Reglamento UE 2016/679) en español,
descargados de EUR-Lex el 2026-11-29 (hashes en `data/raw/manifest.json`).

Limitaciones:
- «Citado» solo comprueba que aparece el número de artículo o anexo; no mide si la respuesta
  es correcta ni completa.
- Se revisaron a mano las respuestas contra el texto oficial, pero solo el texto que muestra
  `run_manual.py`, que corta cada respuesta a 400 caracteres. Tres tienen errores de contenido
  (m03, m05 y m08; detalle en `docs/failure-analysis.md`), así que «10/11 citado» no significa
  «10/11 correcto».
- La corrección se medirá de forma sistemática en la fase 3.