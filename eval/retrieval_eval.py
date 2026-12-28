"""Evalúa la recuperación y el rechazo por umbral. No usa el LLM, así que es rápido y determinista.

Uso (necesita el índice: python -m ingest.build_index):
    python eval/retrieval_eval.py
    python eval/retrieval_eval.py --gate eval/thresholds.json --out eval/results/retrieval.json

Qué mide, por partición (`dev`: con la que se desarrolla y calibra; `test`: preguntas nuevas que no
se usan para ajustar nada):
  - hit@k: algún artículo esperado está entre los k primeros trozos recuperados;
  - recall@4: fracción de los artículos esperados que están entre los 4 primeros trozos (4 = TOP_K);
  - MRR: media de 1/posición del primer trozo esperado (0 si no aparece en los 10 primeros);
  - falsos rechazos: preguntas del corpus cuya mejor similitud queda por debajo del umbral;
  - rechazadas: preguntas fuera del corpus cuya mejor similitud queda por debajo del umbral.
También calibra el umbral con `dev` y lo comprueba en `test`, que es la medida honesta.
"""

import argparse
import json
import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

HERE = Path(__file__).parent
DATASET = HERE / "dataset.jsonl"
K_VALUES = (1, 4, 10)
KINDS = ("dentro", "fuera_facil", "fuera_cercana")
SPLITS = ("dev", "test")


@dataclass
class Result:
    id: str
    split: str
    kind: str
    question: str
    top_score: float
    top: str  # «RGPD 17», el artículo del mejor trozo
    ranks: dict[str, int | None]  # «RGPD 17» -> posición del primer trozo, o None si no salió


def load_dataset(path: Path = DATASET) -> list[dict]:
    return [json.loads(x) for x in path.read_text("utf-8").splitlines() if x.strip()]


def ref(regulation: str, article: str) -> str:
    return f"{regulation} {article}"


def evaluate(rows: list[dict], retriever, k_max: int = max(K_VALUES)) -> list[Result]:
    results = []
    for row in rows:
        hits = retriever.search(row["question"], k_max)
        found: dict[str, int] = {}
        for position, hit in enumerate(hits, start=1):
            found.setdefault(ref(hit.chunk["regulation_name"], hit.chunk["article"]), position)
        results.append(
            Result(
                id=row["id"],
                split=row["split"],
                kind=row["kind"],
                question=row["question"],
                top_score=round(hits[0].score, 4) if hits else 0.0,
                top=ref(hits[0].chunk["regulation_name"], hits[0].chunk["article"]) if hits else "",
                ranks={
                    ref(e["regulation"], e["article"]): found.get(
                        ref(e["regulation"], e["article"])
                    )
                    for e in row["expected"]
                },
            )
        )
    return results


def _mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def summarize(results: list[Result], threshold: float) -> dict:
    inside = [r for r in results if r.kind == "dentro"]
    outside = [r for r in results if r.kind != "dentro"]
    near = [r for r in results if r.kind == "fuera_cercana"]
    summary: dict = {"n_dentro": len(inside), "n_fuera": len(outside), "n_cercanas": len(near)}
    for k in K_VALUES:
        summary[f"hit_at_{k}"] = _mean(
            [float(any(p is not None and p <= k for p in r.ranks.values())) for r in inside]
        )
    summary["recall_at_4"] = _mean(
        [sum(p is not None and p <= 4 for p in r.ranks.values()) / len(r.ranks) for r in inside]
    )
    summary["mrr"] = _mean(
        [max((1 / p for p in r.ranks.values() if p is not None), default=0.0) for r in inside]
    )
    summary["false_reject"] = _mean([float(r.top_score < threshold) for r in inside])
    summary["reject_outside"] = _mean([float(r.top_score < threshold) for r in outside])
    summary["reject_near"] = _mean([float(r.top_score < threshold) for r in near])
    summary["min_dentro"] = min((r.top_score for r in inside), default=None)
    summary["max_fuera"] = max((r.top_score for r in outside), default=None)
    if inside and outside:
        summary["margin"] = round(summary["min_dentro"] - summary["max_fuera"], 4)
    return summary


def best_threshold(results: list[Result], step: float = 0.001) -> dict:
    """Umbral con mayor acierto equilibrado (dentro respondidas, fuera rechazadas).

    Si varios umbrales empatan, se toma el punto medio del tramo, que es el más alejado de ambos
    extremos.
    """
    inside = [r.top_score for r in results if r.kind == "dentro"]
    outside = [r.top_score for r in results if r.kind != "dentro"]
    if not inside or not outside:
        raise ValueError("hacen falta preguntas dentro y fuera del corpus")
    lo, hi = min(inside + outside) - step, max(inside + outside) + step
    candidates = []
    t = lo
    while t <= hi:
        answered = sum(s >= t for s in inside) / len(inside)
        rejected = sum(s < t for s in outside) / len(outside)
        candidates.append((round(t, 4), (answered + rejected) / 2, answered, rejected))
        t += step
    top = max(c[1] for c in candidates)
    plateau = [c for c in candidates if abs(c[1] - top) < 1e-9]
    chosen = plateau[len(plateau) // 2]
    return {
        "threshold": chosen[0],
        "balanced": round(chosen[1], 4),
        "answered_inside": round(chosen[2], 4),
        "rejected_outside": round(chosen[3], 4),
        "range": [plateau[0][0], plateau[-1][0]],
    }


def check_gate(summaries: dict[str, dict], gate: dict) -> list[str]:
    """Compara los resultados con los mínimos de `thresholds.json`. Devuelve los fallos."""
    rules = {
        "min_hit_at_4": ("hit_at_4", lambda value, limit: value >= limit),
        "min_mrr": ("mrr", lambda value, limit: value >= limit),
        "max_false_reject": ("false_reject", lambda value, limit: value <= limit),
        "min_reject_outside": ("reject_outside", lambda value, limit: value >= limit),
    }
    failures = []
    for split, limits in gate.items():
        if split not in summaries:
            failures.append(f"{split}: la partición no está en el dataset")
            continue
        for rule, limit in limits.items():
            if rule not in rules:
                failures.append(f"{split}: regla desconocida «{rule}»")
                continue
            metric, ok = rules[rule]
            value = summaries[split][metric]
            if value is None or not ok(value, limit):
                shown = "sin datos" if value is None else f"{value:.3f}"
                failures.append(f"{split}: {metric} = {shown} incumple {rule} = {limit}")
    return failures


def pct(value: float | None) -> str:
    return "—" if value is None else f"{value * 100:.0f} %"


def markdown(
    summaries: dict[str, dict], threshold: float, calibrated: dict, test_at_cal: dict
) -> str:
    lines = [
        f"### Recuperación y rechazo (umbral {threshold})",
        "",
        "| Métrica | dev | test |",
        "| --- | --- | --- |",
    ]
    d, t = summaries.get("dev", {}), summaries.get("test", {})
    rows = [
        ("Preguntas dentro / fuera", lambda s: f"{s.get('n_dentro', 0)} / {s.get('n_fuera', 0)}"),
        ("hit@1", lambda s: pct(s.get("hit_at_1"))),
        ("hit@4 (TOP_K)", lambda s: pct(s.get("hit_at_4"))),
        ("hit@10", lambda s: pct(s.get("hit_at_10"))),
        ("recall@4", lambda s: pct(s.get("recall_at_4"))),
        ("MRR", lambda s: "—" if s.get("mrr") is None else f"{s['mrr']:.3f}"),
        ("Falsos rechazos", lambda s: pct(s.get("false_reject"))),
        ("Fuera rechazadas", lambda s: pct(s.get("reject_outside"))),
        ("Cercanas rechazadas", lambda s: pct(s.get("reject_near"))),
        ("Margen (mín. dentro − máx. fuera)", lambda s: str(s.get("margin", "—"))),
    ]
    for name, fn in rows:
        lines.append(f"| {name} | {fn(d) if d else '—'} | {fn(t) if t else '—'} |")
    false_reject = test_at_cal.get("false_reject")
    answered = "—" if false_reject is None else pct(1 - false_reject)
    lines += [
        "",
        f"Umbral óptimo en dev: {calibrated['threshold']} (tramo {calibrated['range'][0]}–"
        f"{calibrated['range'][1]}). Con él, en test: dentro respondidas {answered}, "
        f"fuera rechazadas {pct(test_at_cal.get('reject_outside'))}.",
    ]
    return "\n".join(lines)


def print_failures(results: list[Result], threshold: float) -> None:
    print("\nCasos a revisar:")
    shown = 0
    for r in results:
        if r.kind == "dentro":
            missed = not any(p is not None and p <= 4 for p in r.ranks.values())
            if missed or r.top_score < threshold:
                reason = []
                if missed:
                    reason.append(f"esperado fuera de los 4 primeros ({r.ranks}, mejor: {r.top})")
                if r.top_score < threshold:
                    reason.append("falso rechazo")
                print(f"  [{r.split}] {r.id} ({r.top_score:.3f}) {'; '.join(reason)}")
                shown += 1
        elif r.top_score >= threshold:
            print(f"  [{r.split}] {r.id} ({r.top_score:.3f}) {r.kind} respondida (mejor: {r.top})")
            shown += 1
    if not shown:
        print("  ninguno")


def main(argv: list[str] | None = None) -> int:
    from app.config import settings

    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--dataset", type=Path, default=DATASET)
    parser.add_argument("--threshold", type=float, default=settings.similarity_threshold)
    parser.add_argument("--gate", type=Path, help="JSON con los mínimos; falla si no se cumplen")
    parser.add_argument("--out", type=Path, help="guarda los resultados en JSON")
    parser.add_argument(
        "--markdown", type=Path, help="guarda la tabla (p. ej. $GITHUB_STEP_SUMMARY)"
    )
    args = parser.parse_args(argv)

    from app.retrieval import Retriever

    retriever = Retriever(settings)
    results = evaluate(load_dataset(args.dataset), retriever)
    by_split = {s: [r for r in results if r.split == s] for s in SPLITS}
    by_split = {s: rs for s, rs in by_split.items() if rs}
    summaries = {s: summarize(rs, args.threshold) for s, rs in by_split.items()}

    calibrated = best_threshold(by_split["dev"]) if "dev" in by_split else None
    test_at_cal = (
        summarize(by_split["test"], calibrated["threshold"])
        if calibrated and "test" in by_split
        else {}
    )
    table = markdown(summaries, args.threshold, calibrated, test_at_cal) if calibrated else ""
    print(table)
    print_failures(results, args.threshold)

    failures = []
    if args.gate:
        failures = check_gate(summaries, json.loads(args.gate.read_text("utf-8")))
        print("\nComprobación de mínimos:", "OK" if not failures else "FALLA")
        for failure in failures:
            print("  -", failure)

    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(
            json.dumps(
                {
                    "threshold": args.threshold,
                    "top_k": settings.top_k,
                    "embedding_model": retriever.meta["embedding_model"],
                    "n_chunks": retriever.meta["n_chunks"],
                    "summary": summaries,
                    "calibrated_on_dev": calibrated,
                    "test_at_calibrated_threshold": test_at_cal,
                    "gate_failures": failures,
                    "results": [asdict(r) for r in results],
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
    if args.markdown:
        args.markdown.write_text(table + "\n", encoding="utf-8")
    elif os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(table + "\n")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
