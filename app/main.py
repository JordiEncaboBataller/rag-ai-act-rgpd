import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException

from app.config import settings
from app.llm import LLMUnavailable, generate
from app.prompt import build_messages
from app.retrieval import Retriever
from app.schemas import AskRequest, AskResponse, Source


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.retriever = Retriever(settings)
    yield


app = FastAPI(title="RAG AI Act + RGPD", lifespan=lifespan)


@app.get("/health")
def health():
    return {"status": "ok", "chunks": app.state.retriever.meta["n_chunks"]}


@app.post("/ask", response_model=AskResponse)
def ask(req: AskRequest) -> AskResponse:
    start = time.perf_counter()
    hits = app.state.retriever.search(req.question, settings.top_k)
    try:
        answer = generate(build_messages(req.question, hits), settings)
    except LLMUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    sources: dict[tuple[str, str], Source] = {}
    for h in hits:  # una fuente por artículo, la de mayor similitud
        c = h.chunk
        key = (c["regulation"], c["article"])
        if key not in sources:
            sources[key] = Source(
                regulation=c["regulation_name"],
                article=c["article"],
                title=c["article_title"],
                chapter=c["chapter"],
                score=round(h.score, 4),
                snippet=c["text"][:300],
            )
    return AskResponse(
        answer=answer,
        sources=list(sources.values()),
        latency_ms=int((time.perf_counter() - start) * 1000),
    )
