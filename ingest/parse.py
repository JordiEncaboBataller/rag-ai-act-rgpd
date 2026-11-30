"""Extrae artículos y anexos (con capítulo y título) del HTML de EUR-Lex.

EUR-Lex marca la estructura con clases CSS: 'ti-art' (Artículo N), 'sti-art' (título),
'ti-section-1' (CAPÍTULO / SECCIÓN) y 'ti-section-2' (su título). Los anexos usan 'doc-ti'
(«ANEXO N» y, en el párrafo siguiente, su título). Según la versión del documento las
clases llevan o no el prefijo 'oj-', así que se normaliza.
"""

import re
import warnings
from dataclasses import dataclass, field

from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning

ARTICLE_RE = re.compile(r"^Art[ií]culo\s+(\d+)\s*$", re.IGNORECASE)
MARKER_RE = re.compile(r"^(\(?[a-z0-9]{1,4}\)|\d+\.|[—–\-•])$")
ANNEX_RE = re.compile(r"^ANEXO\b")
ANNEX_HEAD_RE = re.compile(r"^ANEXO\s+([IVXLC]+)$")


@dataclass
class Article:
    """Un artículo o un anexo. El campo `number` es «5» para un artículo y «III» para un anexo."""

    regulation: str
    number: str
    chapter: str
    title: str = ""
    lines: list[str] = field(default_factory=list)
    kind: str = "articulo"  # "articulo" | "anexo"

    @property
    def text(self) -> str:
        return "\n".join(self.lines)

    def add_line(self, line: str) -> None:
        # En las listas, EUR-Lex pone el marcador ("a)") y el texto en celdas distintas
        if self.lines and MARKER_RE.match(self.lines[-1]):
            self.lines[-1] = f"{self.lines[-1]} {line}"
        else:
            self.lines.append(line)


def _tokens(tag) -> set[str]:
    return {c.removeprefix("oj-") for c in tag.get("class", [])}


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("\xa0", " ")).strip()


def parse_html(html: str, regulation: str) -> list[Article]:
    with warnings.catch_warnings():
        # EUR-Lex sirve XHTML; el parser HTML de lxml lo lee bien y el aviso solo es ruido
        warnings.simplefilter("ignore", XMLParsedAsHTMLWarning)
        soup = BeautifulSoup(html, "lxml")
    articles: list[Article] = []
    current: Article | None = None
    chapter = ""
    section = ""
    last_heading = "chapter"
    expect_annex_title = False

    # Se leen <p> y también las celdas <td> sin <p>: en las listas de los anexos el texto
    # de cada apartado va en un <span> suelto dentro de la celda.
    for el in soup.find_all(["p", "td"]):
        if el.name == "td" and el.find("p"):
            continue  # sus <p> se procesan por separado
        text = _clean(el.get_text(" ", strip=True))
        if not text:
            continue
        tokens = _tokens(el)

        if "doc-ti" in tokens:
            m = ANNEX_HEAD_RE.match(text)
            if m:
                current = Article(regulation, m.group(1), "Anexos", kind="anexo")
                articles.append(current)
                expect_annex_title = True
                continue
            if expect_annex_title and current is not None and current.kind == "anexo":
                current.title = text
                expect_annex_title = False
                continue
        expect_annex_title = False

        if "ti-art" in tokens or ARTICLE_RE.match(text):
            m = ARTICLE_RE.match(text)
            if m:
                current = Article(regulation, m.group(1), _join(chapter, section))
                articles.append(current)
            continue

        if "ti-section-1" in tokens:
            if text.upper().startswith(("CAPÍTULO", "CAPITULO")):
                chapter, section, last_heading = text, "", "chapter"
            elif text.upper().startswith(("SECCIÓN", "SECCION")):
                section, last_heading = text, "section"
            current = None if ANNEX_RE.match(text) else current
            continue

        if "ti-section-2" in tokens:
            if last_heading == "chapter":
                chapter = f"{chapter} — {text}"
            else:
                section = f"{section} — {text}"
            continue

        if current is None:
            continue
        if "sti-art" in tokens:
            if not current.title and not current.lines:
                current.title = text
            continue
        if any("note" in t for t in tokens):
            continue
        if current.kind == "articulo" and (
            (ANNEX_RE.match(text) and len(text) < 30) or text.startswith("Hecho en")
        ):
            current = None  # fin de los artículos: firma y anexos
            continue

        current.add_line(text)

    return [a for a in articles if a.lines]


def _join(chapter: str, section: str) -> str:
    return f"{chapter} / {section}" if section else chapter
