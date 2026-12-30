import json

from eval import run_e2e as e2e


def row(kind="dentro", expected=("AI Act", "5")):
    return {
        "id": "x1",
        "split": "test",
        "kind": kind,
        "question": "¿Pregunta?",
        "expected": [{"regulation": expected[0], "article": expected[1]}]
        if kind == "dentro"
        else [],
    }


def response(answered=True, attempts=1, cited=("AI Act", "5"), score=0.9):
    cited_sources = [{"regulation": cited[0], "article": cited[1]}] if answered else []
    return {
        "answer": "Respuesta." if answered else "No tengo información sobre eso.",
        "sufficient_context": answered,
        "sources": cited_sources,
        "retrieved": [{"regulation": "AI Act", "article": "5"}],
        "top_score": score,
        "latency_ms": 20000,
        "generated_tokens": 90,
        "attempts": attempts,
    }


def test_answered_question_with_expected_citation():
    r = e2e.evaluate_row(row(), response())
    assert (r["answered"], r["cited_ok"], r["retrieved_ok"], r["refused_by"]) == (
        True,
        True,
        True,
        None,
    )


def test_answer_citing_another_article_is_not_cited_ok():
    r = e2e.evaluate_row(row(), response(cited=("AI Act", "6")))
    assert r["cited_ok"] is False and r["retrieved_ok"] is True


def test_refusal_is_attributed_to_threshold_or_model():
    by_threshold = e2e.evaluate_row(row("fuera_cercana"), response(False, attempts=0, score=0.8))
    by_model = e2e.evaluate_row(row("fuera_cercana"), response(False, attempts=1))
    assert (by_threshold["refused_by"], by_model["refused_by"]) == ("umbral", "modelo")


def test_api_errors_are_recorded_and_counted():
    records = [e2e.evaluate_row(row(), {"error": "HTTP 503"}), e2e.evaluate_row(row(), response())]
    assert "error" in records[0]
    assert e2e.summarize(records)["errors"] == 1


def test_summary_separates_corpus_and_outside_questions():
    records = [
        e2e.evaluate_row(row(), response()),
        e2e.evaluate_row(row(), response(False, attempts=0, score=0.85)),  # falso rechazo
        e2e.evaluate_row(row("fuera_facil"), response(False, attempts=0, score=0.7)),
        e2e.evaluate_row(row("fuera_cercana"), response(False, attempts=1)),
        e2e.evaluate_row(row("fuera_cercana"), response()),  # fuera respondida
    ]
    records[4]["id"] = "mala"
    s = e2e.summarize(records)
    assert (s["dentro_respondidas"], s["dentro_cita_esperado"]) == (0.5, 0.5)
    assert s["fuera_rechazadas"] == 2 / 3
    assert (s["fuera_rechazadas_por_umbral"], s["fuera_rechazadas_por_modelo"]) == (1, 1)
    assert s["fuera_respondidas"] == ["mala"]
    assert s["cercanas_rechazadas"] == 0.5
    assert s["latencia_media_ms"] == 20000  # solo cuenta lo que llamó al LLM


def test_main_writes_results_and_review(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(e2e, "ask_api", lambda question: response())
    out = tmp_path / "e2e.json"

    code = e2e.main(["--split", "test", "--kind", "dentro", "--limit", "3", "--out", str(out)])

    assert code == 0
    saved = json.loads(out.read_text("utf-8"))
    assert len(saved["results"]) == 3
    assert "Correcta: [ ]" in out.with_suffix(".md").read_text("utf-8")
    assert "Preguntas del corpus / fuera" in capsys.readouterr().out
