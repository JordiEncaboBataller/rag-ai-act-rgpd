from typing import Literal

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


class RetrievedRef(BaseModel):
    """Qué se recuperó (aunque la respuesta no lo cite): sirve para medir la recuperación."""

    regulation: str
    article: str
    kind: str = "articulo"
    score: float


class AskResponse(BaseModel):
    answer: str
    sufficient_context: bool  # False si se rechazó la pregunta (sin contexto suficiente)
    sources: list[Source]  # lo que cita la respuesta, ya validado contra lo recuperado
    retrieved: list[RetrievedRef]
    top_score: float
    latency_ms: int
    generated_tokens: int = 0
    attempts: int = 0  # llamadas al LLM (0 si se rechazó antes de llamarlo)


class Citation(BaseModel):
    regulation: Literal["AI Act", "RGPD"]
    kind: Literal["articulo", "anexo"]
    article: str = Field(pattern=r"^(\d+|[IVXLC]+)$")


class ModelOutput(BaseModel):
    """Lo que se exige a la salida del modelo: texto y al menos una cita válida."""

    answer: str = Field(min_length=1)
    citations: list[Citation] = Field(min_length=1)
