from pydantic import BaseModel, Field


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1000)


class Source(BaseModel):
    regulation: str
    article: str  # número del artículo («6») o del anexo («III», si kind es «anexo»)
    title: str
    chapter: str
    score: float
    snippet: str
    kind: str = "articulo"  # "articulo" | "anexo"


class AskResponse(BaseModel):
    answer: str
    sources: list[Source]
    latency_ms: int
