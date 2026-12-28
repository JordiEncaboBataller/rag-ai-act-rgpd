import json
from pathlib import Path

import pytest

from app.config import settings
from app.retrieval import Hit
from eval import retrieval_eval as ev
from ingest.corpus import CORPUS, raw_filename
from ingest.parse import parse_html

EVAL = Path(__file__).resolve().parent.parent / "eval"
RAW = Path(__file__).resolve().parent.parent / "data" / "raw"
SHORT = {"AI Act": "ai-act", "RGPD": "rgpd"}


def result(id, kind, score, ranks=None, split="dev"):
    return ev.Result(id, split, kind, "q", score, "RGPD 1", ranks or {})


# --- dataset ------------------------------------------------------------------------------


def test_dataset_is_well_formed():
    rows = ev.load_dataset()
    assert len({r["id"] for r in rows}) == len(rows)
    assert len({r["question"] for r in rows}) == len(rows), "pregunta repetida"
    for r in rows:
        assert r["split"] in ev.SPLITS and r["kind"] in ev.KINDS, r["id"]
        if r["kind"] == "dentro":
            assert r["expected"], f"{r['id']}: una pregunta del corpus necesita artículos esperados"
        else:
            assert r["expected"] == [], f"{r['id']}: fuera del corpus no puede tener esperados"
        for e in r["expected"]:
            assert e["regulation"] in SHORT, r["id"]


def test_both_splits_cover_every_kind():
    rows = ev.load_dataset()
    for split in ev.SPLITS:
        kinds = {r["kind"] for r in rows if r["split"] == split}
        assert kinds == set(ev.KINDS), split


def test_dev_contains_the_questions_used_to_calibrate_and_develop():
    rows = {r["id"]: r for r in ev.load_dataset()}
    for name in ("manual_questions", "calibration_questions"):
        for line in (EVAL / f"{name}.jsonl").read_text("utf-8").splitlines():
            if line.strip():
                old = json.loads(line)
                assert rows[old["id"]]["split"] == "dev"
                assert rows[old["id"]]["question"] == old["question"]
                assert rows[old["id"]]["kind"] == old.get("kind", "dentro")


def test_expected_articles_exist_in_the_corpus():
    existing = set()
    for key, doc in CORPUS.items():
        path = RAW / raw_filename(key, settings.language)
        if not path.exists():
            pytest.skip(f"falta {path.name}")
        for a in parse_html(path.read_text("utf-8"), key):
            existing.add((doc["short"], a.number))
    for r in ev.load_dataset():
        for e in r["expected"]:
            assert (e["regulation"], e["article"]) in existing, (r["id"], e)


# --- métricas -----------------------------------------------------------------------------


def test_summarize_hits_mrr_and_rejections():
    results = [
        result("a", "dentro", 0.90, {"RGPD 1": 1}),
        result("b", "dentro", 0.88, {"RGPD 2": 3}),
        result("c", "dentro", 0.80, {"RGPD 3": 7}),  # esperado solo en el puesto 7; falso rechazo
        result("d", "dentro", 0.89, {"RGPD 4": None}),
        result("e", "fuera_cercana", 0.86),
        result("f", "fuera_facil", 0.70),
    ]
    s = ev.summarize(results, threshold=0.85)
    assert (s["hit_at_1"], s["hit_at_4"], s["hit_at_10"]) == (0.25, 0.5, 0.75)
    assert s["mrr"] == pytest.approx((1 + 1 / 3 + 1 / 7 + 0) / 4)
    assert s["false_reject"] == 0.25
    assert (s["reject_outside"], s["reject_near"]) == (0.5, 0.0)
    assert (s["min_dentro"], s["max_fuera"], s["margin"]) == (0.80, 0.86, -0.06)


def test_hit_is_any_expected_article_and_recall_is_the_share_found():
    r = result("a", "dentro", 0.9, {"RGPD 45": 2, "RGPD 46": None, "RGPD 49": 9})
    s = ev.summarize([r], threshold=0.8)
    assert s["hit_at_4"] == 1.0
    assert s["recall_at_4"] == pytest.approx(1 / 3)


def test_best_threshold_sits_in_the_middle_of_the_gap():
    results = [result("a", "dentro", 0.90), result("b", "dentro", 0.88)]
    results += [result("c", "fuera_cercana", 0.84), result("d", "fuera_facil", 0.70)]
    best = ev.best_threshold(results)
    assert best["answered_inside"] == best["rejected_outside"] == 1.0
    assert 0.84 < best["threshold"] <= 0.88
    assert best["range"][0] <= best["threshold"] <= best["range"][1]


def test_best_threshold_needs_both_kinds():
    with pytest.raises(ValueError):
        ev.best_threshold([result("a", "dentro", 0.9)])


def test_gate_reports_each_violated_rule():
    summaries = {"test": {"hit_at_4": 0.5, "mrr": 0.7, "false_reject": 0.3, "reject_outside": 0.9}}
    gate = {"test": {"min_hit_at_4": 0.6, "min_mrr": 0.5, "max_false_reject": 0.2}}
    failures = ev.check_gate(summaries, gate)
    assert len(failures) == 2
    assert "hit_at_4" in failures[0] and "false_reject" in failures[1]
    assert ev.check_gate(summaries, {"test": {"min_mrr": 0.5}}) == []
    assert ev.check_gate(summaries, {"dev": {"min_mrr": 0.5}})  # partición inexistente
    assert ev.check_gate(summaries, {"test": {"min_magia": 1}})  # regla desconocida


# --- script completo con un recuperador simulado -----------------------------------------------


class FakeRetriever:
    """Devuelve el artículo esperado en primer lugar con 0,9; para las demás, un artículo ajeno."""

    meta = {"embedding_model": "fake", "n_chunks": 3}

    def __init__(self, rows):
        self.answers = {r["question"]: r for r in rows}

    def search(self, question, k):
        row = self.answers[question]
        if row["expected"]:
            e = row["expected"][0]
            chunk = {"regulation_name": e["regulation"], "article": e["article"]}
            return [Hit(chunk, 0.9)][:k]
        return [Hit({"regulation_name": "RGPD", "article": "1"}, 0.75)][:k]


def test_main_runs_end_to_end_and_writes_results(tmp_path, monkeypatch, capsys):
    rows = ev.load_dataset()
    monkeypatch.setattr("app.retrieval.Retriever", lambda cfg: FakeRetriever(rows))
    out = tmp_path / "res" / "retrieval.json"
    gate = tmp_path / "gate.json"
    gate.write_text(json.dumps({"test": {"min_hit_at_4": 1.0, "min_reject_outside": 1.0}}))

    code = ev.main(["--threshold", "0.85", "--gate", str(gate), "--out", str(out)])

    assert code == 0
    saved = json.loads(out.read_text("utf-8"))
    assert saved["summary"]["test"]["hit_at_4"] == 1.0
    assert saved["calibrated_on_dev"]["answered_inside"] == 1.0
    assert len(saved["results"]) == len(rows)
    assert "Comprobación de mínimos: OK" in capsys.readouterr().out


def test_main_fails_when_the_gate_is_not_met(tmp_path, monkeypatch):
    rows = ev.load_dataset()
    monkeypatch.setattr("app.retrieval.Retriever", lambda cfg: FakeRetriever(rows))
    gate = tmp_path / "gate.json"
    gate.write_text(json.dumps({"test": {"max_false_reject": 0.0}}))
    # con un umbral de 0,95 todas las preguntas del corpus se rechazan
    assert ev.main(["--threshold", "0.95", "--gate", str(gate)]) == 1
