"""Lógica de /ask: recuperar, rechazar sin contexto, generar, validar y reintentar."""

import logging
import re
import time
from collections.abc import Callable
from typing import Protocol

from pydantic import ValidationError

from app.config import Settings
from app.llm import LLMResult
from app.prompt import build_messages, retry_messages
from app.retrieval import Hit
from app.schemas import AskResponse, Citation, ModelOutput, RetrievedRef, Source

logger = logging.getLogger("rag")

REFUSAL = "No tengo información sobre eso."
REFUSAL_PREFIX = "no tengo información"
SNIPPET_CHARS = 300

SOURCES_RE = re.compile(r"\bFuentes?\s*:", re.IGNORECASE)
# «[RGPD, Artículo 33]», «AI Act, Anexo III», «RGPD, Artículos 17, 21»... Los números romanos
# solo en mayúsculas, para no confundir «con» o «de» con un anexo.
_NUM = r"(?:\d+|(?-i:[IVXLC]+))"
CITATION_RE = re.compile(
    rf"(AI\s*Act|RGPD)\s*,?\s*(Art[ií]culos?|Anexos?)\s+({_NUM}(?:\s*(?:,|\by\b|\be\b)\s*{_NUM})*)\b",
    re.IGNORECASE,
)
SPLIT_RE = re.compile(r"\s*(?:,|\by\b|\be\b)\s*", re.IGNORECASE)


class InvalidModelOutput(Exception):
    """El modelo no devolvió una salida válida tras agotar los reintentos."""


class SupportsSearch(Protocol):
    def search(self, question: str, k: int) -> list[Hit]: ...


LLMCallable = Callable[[list[dict], Settings], LLMResult]


def _key(chunk: dict) -> tuple[str, str, str]:
    return chunk["regulation_name"], chunk.get("kind", "articulo"), chunk["article"]


def _label(regulation: str, kind: str, article: str) -> str:
    return f"{regulation}, {'Anexo' if kind == 'anexo' else 'Artículo'} {article}"


def parse_model_output(text: str, hits: list[Hit]) -> ModelOutput | None:
    """Devuelve la salida validada, None si el modelo rechaza, o lanza ValueError.

    El mensaje del ValueError se le devuelve al modelo en el reintento.
    """
    text = text.strip()
    if not text:
        raise ValueError("la respuesta está vacía")
    if text.lower().startswith(REFUSAL_PREFIX):
        return None

    markers = list(SOURCES_RE.finditer(text))
    if not markers:
        raise ValueError("falta la línea final «Fuentes: ...» con las etiquetas del contexto")
    answer = text[: markers[0].start()].strip()
    if not answer:
        raise ValueError("no hay texto de respuesta antes de «Fuentes:»")

    citations: list[Citation] = []
    for regulation, kind, numbers in CITATION_RE.findall(text[markers[0].end() :]):
        for number in SPLIT_RE.split(numbers):
            citation = Citation(
                regulation="AI Act" if regulation.lower().replace(" ", "") == "aiact" else "RGPD",
                kind="anexo" if kind.lower().startswith("anex") else "articulo",
                article=number.upper(),
            )
            if citation not in citations:
                citations.append(citation)
    if not citations:
        raise ValueError(
            "no se reconoce ninguna cita; copia las etiquetas del contexto, "
            "por ejemplo «Fuentes: [RGPD, Artículo 33]»"
        )

    available = {_key(h.chunk) for h in hits}
    unknown = [c for c in citations if (c.regulation, c.kind, c.article) not in available]
    if unknown:
        cited = "; ".join(_label(c.regulation, c.kind, c.article) for c in unknown)
        allowed = "; ".join(_label(*k) for k in sorted(available))
        raise ValueError(
            f"citas que no están en el contexto ({cited}); solo puedes citar: {allowed}"
        )

    try:
        return ModelOutput(answer=answer, citations=citations)
    except ValidationError as exc:  # no debería ocurrir tras las comprobaciones anteriores
        raise ValueError(str(exc)) from exc


def _retrieved(hits: list[Hit]) -> list[RetrievedRef]:
    refs: dict[tuple[str, str, str], RetrievedRef] = {}
    for h in hits:
        regulation, kind, article = _key(h.chunk)
        if (regulation, kind, article) not in refs:
            refs[(regulation, kind, article)] = RetrievedRef(
                regulation=regulation, article=article, kind=kind, score=round(h.score, 4)
            )
    return list(refs.values())


def _sources(output: ModelOutput, hits: list[Hit]) -> list[Source]:
    sources = []
    for citation in output.citations:
        key = (citation.regulation, citation.kind, citation.article)
        hit = next(h for h in hits if _key(h.chunk) == key)  # la de mayor similitud
        c = hit.chunk
        sources.append(
            Source(
                regulation=c["regulation_name"],
                article=c["article"],
                title=c["article_title"],
                chapter=c["chapter"],
                score=round(hit.score, 4),
                snippet=c["text"][:SNIPPET_CHARS],
                kind=c.get("kind", "articulo"),
            )
        )
    return sources


def _response(answer, sufficient, sources, hits, top, attempts, tokens) -> AskResponse:
    return AskResponse(
        answer=answer,
        sufficient_context=sufficient,
        sources=sources,
        retrieved=_retrieved(hits),
        top_score=round(top, 4),
        latency_ms=0,
        generated_tokens=tokens,
        attempts=attempts,
    )


def _answer(question: str, retriever: SupportsSearch, llm: LLMCallable, cfg: Settings, stats):
    hits = retriever.search(question, cfg.top_k)
    top = hits[0].score if hits else 0.0
    stats["top"] = top
    if top < cfg.similarity_threshold:
        stats["outcome"] = "refused_threshold"
        return _response(REFUSAL, False, [], hits, top, 0, 0)

    base = build_messages(question, hits)
    messages = base
    error = ""
    for attempt in range(1, cfg.max_retries + 2):
        stats["attempts"] = attempt
        result = llm(messages, cfg)
        stats["prompt_tokens"] += result.prompt_tokens
        stats["generated_tokens"] += result.generated_tokens
        try:
            output = parse_model_output(result.text, hits)
            break
        except ValueError as exc:
            error = str(exc)
            logger.warning("ask intento %d inválido: %s", attempt, error)
            messages = retry_messages(base, result.text, error)
    else:
        raise InvalidModelOutput(error)

    if output is None:
        stats["outcome"] = "refused_model"
        return _response(
            REFUSAL, False, [], hits, top, stats["attempts"], stats["generated_tokens"]
        )
    stats["outcome"] = "answered"
    return _response(
        output.answer,
        True,
        _sources(output, hits),
        hits,
        top,
        stats["attempts"],
        stats["generated_tokens"],
    )


def answer_question(
    question: str, retriever: SupportsSearch, llm: LLMCallable, cfg: Settings
) -> AskResponse:
    start = time.perf_counter()
    stats = {
        "outcome": "error",
        "top": 0.0,
        "attempts": 0,
        "prompt_tokens": 0,
        "generated_tokens": 0,
    }
    try:
        response = _answer(question, retriever, llm, cfg, stats)
    except Exception as exc:
        logger.error(
            "ask outcome=error type=%s attempts=%d latency_ms=%d generated_tokens=%d",
            type(exc).__name__,
            stats["attempts"],
            int((time.perf_counter() - start) * 1000),
            stats["generated_tokens"],
        )
        raise
    response.latency_ms = int((time.perf_counter() - start) * 1000)
    logger.info(
        "ask outcome=%s top_score=%.3f attempts=%d latency_ms=%d prompt_tokens=%d "
        "generated_tokens=%d",
        stats["outcome"],
        stats["top"],
        stats["attempts"],
        response.latency_ms,
        stats["prompt_tokens"],
        stats["generated_tokens"],
    )
    return response
