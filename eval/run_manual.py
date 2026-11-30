"""Lanza las preguntas manuales contra la API y comprueba si se cita el artículo esperado.

Uso (con la API en marcha): python eval/run_manual.py
Los artículos esperados son una primera propuesta: verifícalos a mano contra el texto oficial.
"""

import json
import os
import re
from pathlib import Path

import httpx

API_URL = os.getenv("API_URL", "http://localhost:8000")
QUESTIONS = Path(__file__).parent / "manual_questions.jsonl"


def main() -> None:
    rows = [json.loads(line) for line in QUESTIONS.read_text("utf-8").splitlines() if line.strip()]
    retrieved_ok = cited_ok = 0
    for row in rows:
        r = httpx.post(f"{API_URL}/ask", json={"question": row["question"]}, timeout=300)
        r.raise_for_status()
        data = r.json()
        got = {(s["regulation"], s["article"]) for s in data["sources"]}
        want = {(e["regulation"], e["article"]) for e in row["expected"]}
        in_sources = want <= got
        in_answer = all(
            re.search(rf"(?:Art[ií]culo|Anexo)\s+{a}\b", data["answer"]) for _, a in want
        )
        retrieved_ok += in_sources
        cited_ok += in_answer
        print(f"\n{row['id']} · {row['question']}")
        print(
            f"  esperado: {sorted(want)} | recuperado: {'sí' if in_sources else 'NO'} "
            f"| citado en la respuesta: {'sí' if in_answer else 'NO'} | {data['latency_ms']} ms"
        )
        print(f"  fuentes: {[f'{a} art. {b}' for a, b in sorted(got)]}")
        print(f"  respuesta: {data['answer'][:400]}")
    n = len(rows)
    print(f"\nRecuperado: {retrieved_ok}/{n} · Citado en la respuesta: {cited_ok}/{n}")


if __name__ == "__main__":
    main()
