import time
from collections.abc import Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException

from app.config import Settings, settings
from app.llm import LLMUnavailable, generate
from app.prompt import build_messages
from app.retrieval import Retriever
from app.schemas import AskRequest, AskResponse, Source

Generator = Callable[[list[dict], Settings], str]


def create_app(
    retriever: Retriever | None = None,
    llm: Generator = generate,
    cfg: Settings = settings,
) -> FastAPI:
    """Crea la API. En los tests se inyectan un retriever y un LLM simulados.

    Sin argumentos (uvicorn app.main:app) carga el índice real al arrancar.
    """

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.retriever = retriever if retriever is not None else Retriever(cfg)
        yield

    app = FastAPI(title="RAG AI Act + RGPD", lifespan=lifespan)

    @app.get("/health")
    def health():
        return {"status": "ok", "chunks": app.state.retriever.meta["n_chunks"]}

    @app.post("/ask", response_model=AskResponse)
    def ask(req: AskRequest) -> AskResponse:
        start = time.perf_counter()
        hits = app.state.retriever.search(req.question, cfg.top_k)
        try:
            answer = llm(build_messages(req.question, hits), cfg)
        except LLMUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

        sources: dict[tuple[str, str, str], Source] = {}
        for h in hits:  # una fuente por artículo o anexo, la de mayor similitud
            c = h.chunk
            kind = c.get("kind", "articulo")
            key = (c["regulation"], kind, c["article"])
            if key not in sources:
                sources[key] = Source(
                    regulation=c["regulation_name"],
                    article=c["article"],
                    title=c["article_title"],
                    chapter=c["chapter"],
                    score=round(h.score, 4),
                    snippet=c["text"][:300],
                    kind=kind,
                )
        return AskResponse(
            answer=answer,
            sources=list(sources.values()),
            latency_ms=int((time.perf_counter() - start) * 1000),
        )

    return app


app = create_app()
