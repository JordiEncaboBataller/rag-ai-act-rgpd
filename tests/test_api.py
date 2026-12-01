"""Pruebas de la API sin cargar FAISS, el modelo de embeddings ni Ollama."""

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.llm import LLMResult, LLMTimeout, LLMUnavailable
from app.main import create_app
from app.prompt import SYSTEM_PROMPT
from app.retrieval import Hit

QUESTION = "¿Cuándo tiene derecho una persona a que se supriman sus datos personales?"


def chunk(regulation, name, article, title, text, kind="articulo", part=0):
    return {
        "id": f"{regulation}-{article}-{part}",
        "regulation": regulation,
        "regulation_name": name,
        "article": article,
        "article_title": title,
        "chapter": "Capítulo de prueba",
        "part": part,
        "text": text,
        "kind": kind,
    }


HITS = [
    Hit(chunk("rgpd", "RGPD", "17", "Derecho de supresión", "Derecho al olvido."), 0.91),
    Hit(chunk("rgpd", "RGPD", "17", "Derecho de supresión", "Segunda parte.", part=1), 0.9),
    Hit(chunk("ai-act", "AI Act", "5", "Prácticas prohibidas", "Quedan prohibidas..."), 0.88),
    Hit(
        chunk("ai-act", "AI Act", "III", "Sistemas de alto riesgo", "1. Biometría", kind="anexo"),
        0.86,
    ),
]


class FakeRetriever:
    meta = {"n_chunks": 4}

    def __init__(self, hits):
        self.hits = hits
        self.calls = []

    def search(self, question, k):
        self.calls.append((question, k))
        return self.hits


@pytest.fixture
def retriever():
    return FakeRetriever(HITS)


@pytest.fixture
def llm_calls():
    return []


@pytest.fixture
def client(retriever, llm_calls):
    def fake_llm(messages, cfg):
        llm_calls.append(messages)
        return LLMResult("Respuesta de prueba.\nFuentes: [RGPD, Artículo 17]", 50, 12)

    with TestClient(create_app(retriever=retriever, llm=fake_llm)) as c:
        yield c


def test_ask_returns_answer_with_the_cited_source(client):
    r = client.post("/ask", json={"question": QUESTION})
    assert r.status_code == 200
    data = r.json()
    assert data["answer"] == "Respuesta de prueba."
    assert data["sufficient_context"] is True
    assert isinstance(data["latency_ms"], int)
    assert (data["attempts"], data["generated_tokens"]) == (1, 12)
    # Las fuentes son solo lo que cita la respuesta, con la mayor similitud de ese artículo
    assert [(s["regulation"], s["kind"], s["article"]) for s in data["sources"]] == [
        ("RGPD", "articulo", "17")
    ]
    assert data["sources"][0]["score"] == 0.91


def test_ask_also_reports_what_was_retrieved(client):
    data = client.post("/ask", json={"question": QUESTION}).json()
    # 4 trozos recuperados, pero el art. 17 aparece dos veces: 3 referencias
    assert [(r["regulation"], r["kind"], r["article"]) for r in data["retrieved"]] == [
        ("RGPD", "articulo", "17"),
        ("AI Act", "articulo", "5"),
        ("AI Act", "anexo", "III"),
    ]
    assert data["top_score"] == 0.91


def test_question_without_context_is_refused_without_calling_the_llm(llm_calls):
    far = [Hit(chunk("rgpd", "RGPD", "5", "Principios", "Texto."), 0.75)]

    def llm(messages, cfg):
        llm_calls.append(messages)
        return LLMResult("no debería llamarse")

    with TestClient(create_app(retriever=FakeRetriever(far), llm=llm)) as c:
        data = c.post("/ask", json={"question": "¿Cuál es la receta de la tortilla?"}).json()
    assert llm_calls == []
    assert data["sufficient_context"] is False
    assert data["sources"] == []
    assert data["answer"] == "No tengo información sobre eso."
    assert data["attempts"] == 0


def test_prompt_has_question_and_labelled_context(client, llm_calls):
    client.post("/ask", json={"question": QUESTION})
    system, user = llm_calls[0]
    assert system == {"role": "system", "content": SYSTEM_PROMPT}
    text = user["content"]
    assert QUESTION in text
    assert "[RGPD, Artículo 17] (Derecho de supresión)" in text
    assert "[AI Act, Anexo III] (Sistemas de alto riesgo)" in text


def test_search_uses_configured_top_k(client, retriever):
    client.post("/ask", json={"question": QUESTION})
    assert retriever.calls == [(QUESTION, settings.top_k)]


def test_llm_down_returns_503(retriever):
    def broken(messages, cfg):
        raise LLMUnavailable("Ollama no responde")

    with TestClient(create_app(retriever=retriever, llm=broken)) as c:
        r = c.post("/ask", json={"question": QUESTION})
    assert r.status_code == 503
    assert "Ollama" in r.json()["detail"]


def test_llm_timeout_returns_504(retriever):
    def slow(messages, cfg):
        raise LLMTimeout("tardó demasiado")

    with TestClient(create_app(retriever=retriever, llm=slow)) as c:
        assert c.post("/ask", json={"question": QUESTION}).status_code == 504


def test_invalid_model_output_after_retries_returns_502(retriever):
    with TestClient(
        create_app(retriever=retriever, llm=lambda m, c: LLMResult("sin fuentes"))
    ) as c:
        r = c.post("/ask", json={"question": QUESTION})
    assert r.status_code == 502
    assert "Fuentes" in r.json()["detail"]


@pytest.mark.parametrize("payload", [{"question": "ab"}, {"question": "x" * 1001}, {}])
def test_invalid_question_is_rejected_before_calling_the_llm(client, llm_calls, payload):
    assert client.post("/ask", json=payload).status_code == 422
    assert llm_calls == []


def test_health_reports_number_of_chunks(client):
    assert client.get("/health").json() == {"status": "ok", "chunks": 4}
