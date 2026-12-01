from dataclasses import replace

import pytest

from app.config import settings
from app.llm import LLMResult, LLMTimeout
from app.retrieval import Hit
from app.service import REFUSAL, InvalidModelOutput, answer_question, parse_model_output

CFG = replace(settings, similarity_threshold=0.867, max_retries=2, top_k=4)


def hit(regulation="RGPD", article="33", score=0.9, kind="articulo", text="Texto."):
    chunk = {
        "id": f"{regulation}-{article}-0",
        "regulation": regulation.lower().replace(" ", "-"),
        "regulation_name": regulation,
        "article": article,
        "article_title": "Título",
        "chapter": "Capítulo",
        "part": 0,
        "text": text,
        "kind": kind,
    }
    return Hit(chunk, score)


HITS = [
    hit("RGPD", "33", 0.91),
    hit("RGPD", "17", 0.89),
    hit("RGPD", "21", 0.88),
    hit("AI Act", "III", 0.87, kind="anexo"),
]
GOOD = "Hay que notificarlo en 72 horas.\nFuentes: [RGPD, Artículo 33]"


class FakeRetriever:
    def __init__(self, hits):
        self.hits = hits

    def search(self, question, k):
        return self.hits[:k]


class FakeLLM:
    def __init__(self, outputs):
        self.outputs = list(outputs)
        self.calls = []

    def __call__(self, messages, cfg):
        self.calls.append(messages)
        out = self.outputs.pop(0)
        if isinstance(out, Exception):
            raise out
        return LLMResult(out, prompt_tokens=10, generated_tokens=20)


def ask(llm, hits=HITS):
    return answer_question("¿Plazo?", FakeRetriever(hits), llm, CFG)


# --- parse_model_output -------------------------------------------------------------------


def test_parses_answer_and_citation():
    out = parse_model_output(GOOD, HITS)
    assert out.answer == "Hay que notificarlo en 72 horas."
    assert [(c.regulation, c.kind, c.article) for c in out.citations] == [
        ("RGPD", "articulo", "33")
    ]


def test_parses_sources_on_the_same_line_as_the_answer():
    out = parse_model_output("Respuesta corta. Fuentes: RGPD, Artículo 33.", HITS)
    assert out.citations[0].article == "33"


def test_parses_lists_annexes_and_several_regulations():
    text = "Respuesta.\nFuentes: [RGPD, Artículos 17 y 21], [AI Act, Anexo III]"
    out = parse_model_output(text, HITS)
    assert [(c.regulation, c.kind, c.article) for c in out.citations] == [
        ("RGPD", "articulo", "17"),
        ("RGPD", "articulo", "21"),
        ("AI Act", "anexo", "III"),
    ]


def test_words_after_a_citation_are_not_mistaken_for_roman_numerals():
    out = parse_model_output("Respuesta.\nFuentes: RGPD, Artículo 33 con detalle", HITS)
    assert [c.article for c in out.citations] == ["33"]


def test_repeated_sources_line_keeps_the_valid_citations():
    text = "Respuesta.\nFuentes: [RGPD, Artículo 33] Fuentes: [Reglamento, Artículo N]."
    out = parse_model_output(text, HITS)
    assert out.answer == "Respuesta."
    assert [c.article for c in out.citations] == ["33"]


def test_model_refusal_returns_none():
    assert parse_model_output("No tengo información sobre eso.", HITS) is None


@pytest.mark.parametrize(
    ("text", "fragment"),
    [
        ("", "vacía"),
        ("Respuesta sin fuentes.", "Fuentes"),
        ("Respuesta.\nFuentes: [Reglamento, Artículo N]", "ninguna cita"),
        ("Fuentes: [RGPD, Artículo 33]", "texto de respuesta"),
        ("Respuesta.\nFuentes: [RGPD, Artículo 99]", "RGPD, Artículo 99"),
        ("Respuesta.\nFuentes: [AI Act, Artículo 33]", "AI Act, Artículo 33"),
    ],
)
def test_invalid_outputs_explain_what_is_wrong(text, fragment):
    with pytest.raises(ValueError, match=fragment):
        parse_model_output(text, HITS)


# --- answer_question ----------------------------------------------------------------------


def test_refuses_below_threshold_without_calling_the_llm():
    llm = FakeLLM([])
    resp = ask(llm, hits=[hit(score=0.80)])
    assert llm.calls == []
    assert (resp.sufficient_context, resp.answer, resp.sources) == (False, REFUSAL, [])
    assert resp.attempts == 0
    assert resp.top_score == 0.8
    assert [r.article for r in resp.retrieved] == ["33"]


def test_refuses_when_nothing_is_retrieved():
    assert ask(FakeLLM([]), hits=[]).sufficient_context is False


def test_answers_with_only_the_cited_sources():
    resp = ask(FakeLLM([GOOD]))
    assert resp.sufficient_context is True
    assert [(s.regulation, s.article) for s in resp.sources] == [("RGPD", "33")]
    assert resp.sources[0].snippet == "Texto."
    assert (resp.attempts, resp.generated_tokens) == (1, 20)
    assert len(resp.retrieved) == 4


def test_retries_with_feedback_and_sums_tokens():
    llm = FakeLLM(["Respuesta sin fuentes.", GOOD])
    resp = ask(llm)
    assert (resp.attempts, resp.generated_tokens) == (2, 40)
    assert len(llm.calls[1]) == len(llm.calls[0]) + 2
    assert "no es válida" in llm.calls[1][-1]["content"]
    assert "Fuentes" in llm.calls[1][-1]["content"]


def test_retries_when_the_citation_was_not_in_the_context():
    llm = FakeLLM(["Respuesta.\nFuentes: [RGPD, Artículo 99]", GOOD])
    resp = ask(llm)
    assert resp.attempts == 2
    assert "RGPD, Artículo 99" in llm.calls[1][-1]["content"]


def test_gives_up_after_the_configured_retries():
    llm = FakeLLM(["mal", "mal", "mal"])
    with pytest.raises(InvalidModelOutput):
        ask(llm)
    assert len(llm.calls) == 3  # intento inicial + 2 reintentos


def test_model_refusal_is_reported_as_insufficient_context():
    resp = ask(FakeLLM(["No tengo información sobre eso."]))
    assert (resp.sufficient_context, resp.sources, resp.attempts) == (False, [], 1)


def test_llm_errors_are_not_retried():
    llm = FakeLLM([LLMTimeout("lento"), GOOD])
    with pytest.raises(LLMTimeout):
        ask(llm)
    assert len(llm.calls) == 1
