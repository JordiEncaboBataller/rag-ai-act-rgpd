"""Calibra el umbral de rechazo con la similitud del mejor trozo de cada pregunta.

No usa la API ni el LLM: solo el índice, así que tarda unos segundos.
Uso: python eval/calibrate_threshold.py
Preguntas: eval/calibration_questions.jsonl (kind: dentro | fuera_facil | fuera_cercana).
"""

import json
from pathlib import Path

import numpy as np

QUESTIONS = Path(__file__).parent / "calibration_questions.jsonl"
STEP = 0.005


def sweep(rows: list[dict]) -> list[dict]:
    """Para cada umbral: % de preguntas dentro respondidas y % de fuera rechazadas."""
    inside = np.array([r["score"] for r in rows if r["kind"] == "dentro"])
    outside = np.array([r["score"] for r in rows if r["kind"] != "dentro"])
    near = np.array([r["score"] for r in rows if r["kind"] == "fuera_cercana"])
    scores = [r["score"] for r in rows]
    result = []
    for t in np.arange(min(scores) - STEP, max(scores) + 2 * STEP, STEP):
        answered = float((inside >= t).mean())
        rejected = float((outside < t).mean())
        result.append(
            {
                "threshold": round(float(t), 3),
                "answered_inside": answered,
                "rejected_outside": rejected,
                "rejected_near": float((near < t).mean()) if len(near) else float("nan"),
                "balanced": (answered + rejected) / 2,
            }
        )
    return result


def main() -> None:
    from app.config import settings
    from app.retrieval import Retriever

    rows = [json.loads(x) for x in QUESTIONS.read_text("utf-8").splitlines() if x.strip()]
    retriever = Retriever(settings)
    for r in rows:
        hit = retriever.search(r["question"], 1)[0]
        r["score"] = hit.score
        r["top"] = f"{hit.chunk['regulation_name']} art. {hit.chunk['article']}"

    print("\nMejor trozo por pregunta (ordenado por puntuación):")
    for r in sorted(rows, key=lambda r: -r["score"]):
        print(
            f"  {r['score']:.3f} | {r['kind']:<13} | {r['id']} | {r['top']:<16} | "
            f"{r['question'][:55]}"
        )

    print("\nResumen por tipo:")
    for kind in ("dentro", "fuera_facil", "fuera_cercana"):
        s = np.array([r["score"] for r in rows if r["kind"] == kind])
        print(
            f"  {kind:<13} n={len(s):<3} min={s.min():.3f}  media={s.mean():.3f}  max={s.max():.3f}"
        )

    table = sweep(rows)
    print("\nBarrido de umbrales:")
    print("  umbral | dentro respondidas | fuera rechazadas | cercanas rechazadas")
    for row in table:
        print(
            f"  {row['threshold']:.3f}  |        {row['answered_inside']:>4.0%}        |"
            f"       {row['rejected_outside']:>4.0%}       |        {row['rejected_near']:>4.0%}"
        )

    best = max(table, key=lambda row: (row["balanced"], -row["threshold"]))
    print(
        f"\nMejor umbral (equilibrio entre responder lo que está y rechazar lo que no): "
        f"{best['threshold']:.3f}  ->  responde {best['answered_inside']:.0%} de las de dentro, "
        f"rechaza {best['rejected_outside']:.0%} de las de fuera"
    )


if __name__ == "__main__":
    main()
