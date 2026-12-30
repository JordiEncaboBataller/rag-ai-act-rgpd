"""Evaluación de punta a punta: pregunta -> API (recuperación + LLM + validación) -> respuesta.

Necesita la API en marcha (uvicorn app.main:app) y Ollama. Es lenta (≈20 s por pregunta respondida)
y por eso no corre en el CI. Guarda las respuestas completas para revisarlas.

Uso:
    python eval/run_e2e.py                    # partición test
    python eval/run_e2e.py --split all        # las 95 preguntas (≈30 min)
    python eval/run_e2e.py --kind fuera_cercana

Qué mide, sin LLM juez (un modelo de 3B no es fiable para juzgar):
  - preguntas del corpus: respondidas, y con el artículo esperado entre las fuentes citadas;
  - preguntas de fuera: rechazadas (por el umbral o por el propio modelo) y cuáles se respondieron.
La corrección y la fidelidad se revisan a mano en el informe `e2e_review_*.md` que genera.
"""

import argparse
import json
import os
import sys
from pathlib import Path

import httpx

try:
    from eval.retrieval_eval import SPLITS, load_dataset, ref
except ModuleNotFoundError:  # al ejecutar «python eval/run_e2e.py» la raíz no está en sys.path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from eval.retrieval_eval import SPLITS, load_dataset, ref

API_URL = os.getenv("API_URL", "http://localhost:8000")
RESULTS = Path(__file__).parent / "results"


def ask_api(question: str, timeout: float = 300) -> dict:
    """Devuelve la respuesta de /ask, o {"error": ...} si la API falla."""
    try:
        r = httpx.post(f"{API_URL}/ask", json={"question": question}, timeout=timeout)
    except httpx.HTTPError as exc:
        return {"error": f"{type(exc).__name__}: {exc}"}
    if r.status_code != 200:
        return {"error": f"HTTP {r.status_code}: {r.text[:200]}"}
    return r.json()


def evaluate_row(row: dict, response: dict) -> dict:
    record = {k: row[k] for k in ("id", "split", "kind", "question")}
    record["expected"] = [ref(e["regulation"], e["article"]) for e in row["expected"]]
    if "error" in response:
        return {**record, "error": response["error"]}
    expected = set(record["expected"])
    cited = [ref(s["regulation"], s["article"]) for s in response["sources"]]
    retrieved = [ref(s["regulation"], s["article"]) for s in response["retrieved"]]
    answered = response["sufficient_context"]
    if answered:
        refused_by = None
    else:
        refused_by = "umbral" if response["attempts"] == 0 else "modelo"
    return {
        **record,
        "answered": answered,
        "refused_by": refused_by,
        "retrieved_ok": bool(expected & set(retrieved)),
        "cited_ok": bool(expected & set(cited)),
        "cited": cited,
        "top_score": response["top_score"],
        "attempts": response["attempts"],
        "generated_tokens": response["generated_tokens"],
        "latency_ms": response["latency_ms"],
        "answer": response["answer"],
    }


def _rate(count: int, total: int) -> float | None:
    return count / total if total else None


def summarize(records: list[dict]) -> dict:
    ok = [r for r in records if "error" not in r]
    inside = [r for r in ok if r["kind"] == "dentro"]
    outside = [r for r in ok if r["kind"] != "dentro"]
    near = [r for r in outside if r["kind"] == "fuera_cercana"]
    llm = [r for r in ok if r["attempts"] > 0]
    answered_inside = [r for r in inside if r["answered"]]
    return {
        "errors": len(records) - len(ok),
        "n_dentro": len(inside),
        "dentro_respondidas": _rate(len(answered_inside), len(inside)),
        "dentro_cita_esperado": _rate(sum(r["cited_ok"] for r in inside), len(inside)),
        "dentro_cita_esperado_si_responde": _rate(
            sum(r["cited_ok"] for r in answered_inside), len(answered_inside)
        ),
        "n_fuera": len(outside),
        "fuera_rechazadas": _rate(sum(not r["answered"] for r in outside), len(outside)),
        "fuera_rechazadas_por_umbral": sum(r["refused_by"] == "umbral" for r in outside),
        "fuera_rechazadas_por_modelo": sum(r["refused_by"] == "modelo" for r in outside),
        "cercanas_rechazadas": _rate(sum(not r["answered"] for r in near), len(near)),
        "fuera_respondidas": [r["id"] for r in outside if r["answered"]],
        "con_reintento": sum(r["attempts"] > 1 for r in ok),
        "latencia_media_ms": (sum(r["latency_ms"] for r in llm) / len(llm)) if llm else None,
        "tokens_generados_medios": (
            sum(r["generated_tokens"] for r in llm) / len(llm) if llm else None
        ),
    }


def pct(value: float | None) -> str:
    return "—" if value is None else f"{value * 100:.0f} %"


def format_summary(s: dict) -> str:
    latency = "—" if s["latencia_media_ms"] is None else f"{s['latencia_media_ms'] / 1000:.1f} s"
    tokens = s["tokens_generados_medios"]
    return "\n".join(
        [
            "| Métrica | Valor |",
            "| --- | --- |",
            f"| Preguntas del corpus / fuera | {s['n_dentro']} / {s['n_fuera']} |",
            f"| Del corpus respondidas | {pct(s['dentro_respondidas'])} |",
            f"| Del corpus con el artículo esperado citado | {pct(s['dentro_cita_esperado'])} |",
            f"| Fuera rechazadas (total) | {pct(s['fuera_rechazadas'])} |",
            f"| · por el umbral / por el modelo | {s['fuera_rechazadas_por_umbral']} / "
            f"{s['fuera_rechazadas_por_modelo']} |",
            f"| Cercanas rechazadas | {pct(s['cercanas_rechazadas'])} |",
            f"| Fuera que se respondieron | {', '.join(s['fuera_respondidas']) or 'ninguna'} |",
            f"| Respuestas con reintento | {s['con_reintento']} |",
            f"| Latencia media (con LLM) | {latency} |",
            f"| Tokens generados (media) | {'—' if tokens is None else f'{tokens:.0f}'} |",
            f"| Errores de la API | {s['errors']} |",
        ]
    )


def review_markdown(records: list[dict]) -> str:
    """Informe para revisar a mano: todo lo respondido, con lo esperado y lo citado."""
    lines = [
        "# Revisión de respuestas",
        "",
        "Para cada respuesta: ¿es correcta según el texto del artículo? ¿dice algo que no está",
        "en lo citado? Anota el resultado al lado.",
        "",
    ]
    for r in records:
        if "error" in r:
            lines += [f"## {r['id']} · ERROR", "", r["error"], ""]
            continue
        if not r["answered"] and r["kind"] == "dentro":
            lines += [
                f"## {r['id']} · rechazada por error ({r['refused_by']}, {r['top_score']})",
                "",
                f"> {r['question']}",
                "",
            ]
        elif r["answered"]:
            flag = "" if r["kind"] == "dentro" else " · **FUERA DEL CORPUS RESPONDIDA**"
            lines += [
                f"## {r['id']} · {r['kind']}{flag}",
                "",
                f"> {r['question']}",
                "",
                f"- Esperado: {', '.join(r['expected']) or '—'} · citado: {', '.join(r['cited'])}",
                f"- Puntuación {r['top_score']} · {r['attempts']} intento(s) · "
                f"{r['latency_ms']} ms",
                "",
                r["answer"],
                "",
                "- Correcta: [ ]   Fiel a lo citado: [ ]",
                "",
            ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--split", choices=[*SPLITS, "all"], default="test")
    parser.add_argument("--kind", choices=["dentro", "fuera_facil", "fuera_cercana"])
    parser.add_argument("--limit", type=int, help="solo las primeras N preguntas (para probar)")
    parser.add_argument("--out", type=Path, help="JSON con todas las respuestas")
    args = parser.parse_args(argv)

    rows = [
        r
        for r in load_dataset()
        if args.split in ("all", r["split"]) and args.kind in (None, r["kind"])
    ]
    if args.limit:
        rows = rows[: args.limit]
    records = []
    for i, row in enumerate(rows, start=1):
        record = evaluate_row(row, ask_api(row["question"]))
        records.append(record)
        state = record.get("error") or ("respondida" if record["answered"] else "rechazada")
        print(f"[{i}/{len(rows)}] {row['id']:<5} {state}", flush=True)

    summary = summarize(records)
    table = format_summary(summary)
    print("\n" + table)

    out = args.out or RESULTS / f"e2e_{args.split}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps({"summary": summary, "results": records}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    out.with_suffix(".md").write_text(review_markdown(records) + "\n", encoding="utf-8")
    print(f"\nGuardado en {out} y {out.with_suffix('.md')}")
    return 1 if summary["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
