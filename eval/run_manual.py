"""Lanza las preguntas manuales contra la API y comprueba recuperación y citas.

Uso (con la API en marcha): python eval/run_manual.py
Los artículos esperados son una primera propuesta: verifícalos a mano contra el texto oficial.

Mide por separado:
  - recuperado: el artículo esperado estaba entre los trozos recuperados (campo «retrieved»);
  - citado: el modelo lo citó y la validación lo aceptó (campo «sources»).
Después comprueba el rechazo con las preguntas fuera del corpus de calibración.
"""

import json
import os
from pathlib import Path

import httpx

API_URL = os.getenv("API_URL", "http://localhost:8000")
HERE = Path(__file__).parent
QUESTIONS = HERE / "manual_questions.jsonl"
CALIBRATION = HERE / "calibration_questions.jsonl"


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text("utf-8").splitlines() if line.strip()]


def ask(question: str) -> dict | None:
    r = httpx.post(f"{API_URL}/ask", json={"question": question}, timeout=300)
    if r.status_code != 200:
        print(f"  ERROR {r.status_code}: {r.json().get('detail', r.text)[:200]}")
        return None
    return r.json()


def main() -> None:
    rows = read_jsonl(QUESTIONS)
    retrieved_ok = cited_ok = refused = failed = 0
    latencies = []
    for row in rows:
        print(f"\n{row['id']} · {row['question']}")
        data = ask(row["question"])
        if data is None:
            failed += 1
            continue
        want = {(e["regulation"], e["article"]) for e in row["expected"]}
        retrieved = {(s["regulation"], s["article"]) for s in data["retrieved"]}
        cited = {(s["regulation"], s["article"]) for s in data["sources"]}
        retrieved_ok += want <= retrieved
        cited_ok += want <= cited
        refused += not data["sufficient_context"]
        latencies.append(data["latency_ms"])
        print(
            f"  esperado: {sorted(want)} | recuperado: {'sí' if want <= retrieved else 'NO'} "
            f"| citado: {'sí' if want <= cited else 'NO'} | contexto suficiente: "
            f"{'sí' if data['sufficient_context'] else 'NO'} | puntuación {data['top_score']:.3f}"
        )
        print(
            f"  {data['latency_ms']} ms · {data['generated_tokens']} tokens · "
            f"{data['attempts']} intento(s) · cita: {sorted(cited)}"
        )
        print(f"  respuesta: {data['answer'][:400]}")

    n = len(rows)
    mean = sum(latencies) / len(latencies) if latencies else 0
    print(f"\nRecuperado: {retrieved_ok}/{n} · Citado: {cited_ok}/{n} · Rechazadas: {refused}/{n}")
    print(f"Errores de la API: {failed} · Latencia media: {mean / 1000:.1f} s")

    outside = [r for r in read_jsonl(CALIBRATION) if r["kind"] != "dentro"]
    rejected = 0
    for row in outside:
        data = ask(row["question"])
        rejected += bool(data) and not data["sufficient_context"]
    print(
        f"Fuera del corpus rechazadas: {rejected}/{len(outside)} "
        "(son las mismas preguntas con las que se calibró el umbral: es una comprobación, "
        "no una medida independiente)"
    )


if __name__ == "__main__":
    main()
