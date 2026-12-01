import logging
from collections.abc import Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException

from app.config import Settings, settings
from app.llm import LLMResult, LLMTimeout, LLMUnavailable, generate
from app.retrieval import Retriever
from app.schemas import AskRequest, AskResponse
from app.service import InvalidModelOutput, answer_question

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

Generator = Callable[[list[dict], Settings], LLMResult]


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
        try:
            return answer_question(req.question, app.state.retriever, llm, cfg)
        except LLMTimeout as exc:
            raise HTTPException(status_code=504, detail=str(exc)) from exc
        except LLMUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except InvalidModelOutput as exc:
            raise HTTPException(
                status_code=502, detail=f"El modelo no devolvió una respuesta válida: {exc}"
            ) from exc

    return app


app = create_app()
