# Medición base de la fase 1

Fecha: 2026-11-30. Conjunto: 10 preguntas manuales (`eval/manual_questions.jsonl`).

| Métrica | Resultado |
| --- | --- |
| Artículo esperado entre las fuentes recuperadas | 9/10 |
| Artículo esperado citado en la respuesta | 9/10 |
| Latencia media por pregunta | ≈21 s (15-29 s) |

Configuración: qwen2.5:3b en Ollama (100 % CPU, contexto 4096), multilingual-e5-small,
trozos de hasta 1.800 caracteres, índice FAISS exacto, top 4, máximo 250 tokens de respuesta.
Textos: AI Act (Reglamento UE 2024/1689) y RGPD (Reglamento UE 2016/679) en español,
descargados de EUR-Lex el 2026-11-29 (hashes en `data/raw/manifest.json`).

Limitación: «citado» solo comprueba que aparece el número de artículo; no mide si la
respuesta es correcta ni completa. Eso se medirá en la fase 3.