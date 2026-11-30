"""Trocea por artículo (o anexo) y, si es largo, por apartados."""

import re
from dataclasses import asdict, dataclass

from ingest.corpus import CORPUS
from ingest.parse import Article

SENTENCE_RE = re.compile(r"(?<=[.;:])\s+")


@dataclass
class Chunk:
    id: str
    regulation: str
    regulation_name: str
    article: str
    article_title: str
    chapter: str
    part: int
    text: str
    kind: str = "articulo"  # "articulo" | "anexo"

    @property
    def label(self) -> str:
        """Cómo se cita: «AI Act, Artículo 6» o «AI Act, Anexo III»."""
        kind = "Anexo" if self.kind == "anexo" else "Artículo"
        return f"{self.regulation_name}, {kind} {self.article}"

    @property
    def header(self) -> str:
        title = f" — {self.article_title}" if self.article_title else ""
        return f"{self.label}{title}"

    @property
    def embed_text(self) -> str:
        return f"{self.header}\n{self.text}"

    def to_dict(self) -> dict:
        return asdict(self)


def _split_long(paragraph: str, max_chars: int) -> list[str]:
    if len(paragraph) <= max_chars:
        return [paragraph]
    pieces, buf = [], ""
    for sentence in SENTENCE_RE.split(paragraph):
        while len(sentence) > max_chars:  # frase enorme: corte duro
            if buf:
                pieces.append(buf)
                buf = ""
            pieces.append(sentence[:max_chars])
            sentence = sentence[max_chars:]
        if buf and len(buf) + 1 + len(sentence) > max_chars:
            pieces.append(buf)
            buf = sentence
        else:
            buf = f"{buf} {sentence}".strip()
    if buf:
        pieces.append(buf)
    return pieces


def chunk_article(article: Article, max_chars: int) -> list[Chunk]:
    name = CORPUS[article.regulation]["short"]
    prefix = "anexo" if article.kind == "anexo" else "art"
    parts: list[str] = []
    buf = ""
    for paragraph in article.lines:
        for piece in _split_long(paragraph, max_chars):
            if buf and len(buf) + 1 + len(piece) > max_chars:
                parts.append(buf)
                buf = piece
            else:
                buf = f"{buf}\n{piece}" if buf else piece
    if buf:
        parts.append(buf)

    return [
        Chunk(
            id=f"{article.regulation}-{prefix}{article.number}-{i}",
            regulation=article.regulation,
            regulation_name=name,
            article=article.number,
            article_title=article.title,
            chapter=article.chapter,
            part=i,
            text=text,
            kind=article.kind,
        )
        for i, text in enumerate(parts)
    ]
