"""Pruebas de la API sin cargar FAISS, el modelo de embeddings ni Ollama."""

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.llm import LLMUnavailable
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
        return "Respuesta de prueba.\nFuentes: [RGPD, Artículo 17]"

    with TestClient(create_app(retriever=retriever, llm=fake_llm)) as c:
        yield c


def test_ask_returns_answer_and_one_source_per_article(client):
    r = client.post("/ask", json={"question": QUESTION})
    assert r.status_code == 200
    data = r.json()
    assert data["answer"].startswith("Respuesta de prueba.")
    assert isinstance(data["latency_ms"], int)
    # 4 trozos recuperados, pero el art. 17 aparece dos veces: 3 fuentes
    assert [(s["regulation"], s["kind"], s["article"]) for s in data["sources"]] == [
        ("RGPD", "articulo", "17"),
        ("AI Act", "articulo", "5"),
        ("AI Act", "anexo", "III"),
    ]
    assert data["sources"][0]["score"] == 0.91  # se conserva la mayor similitud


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


@pytest.mark.parametrize("payload", [{"question": "ab"}, {"question": "x" * 1001}, {}])
def test_invalid_question_is_rejected_before_calling_the_llm(client, llm_calls, payload):
    assert client.post("/ask", json=payload).status_code == 422
    assert llm_calls == []


def test_health_reports_number_of_chunks(client):
    assert client.get("/health").json() == {"status": "ok", "chunks": 4}
