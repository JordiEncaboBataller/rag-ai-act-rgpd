"""Comprueba el corpus real (data/raw). Se omite si los HTML no están en el repositorio."""

import hashlib
import json
from pathlib import Path

import pytest

from app.config import settings
from ingest.build_index import count_problems
from ingest.chunk import chunk_article
from ingest.corpus import CORPUS, raw_filename
from ingest.parse import Article, parse_html

RAW = Path(__file__).resolve().parent.parent / "data" / "raw"


def raw_path(key: str) -> Path:
    path = RAW / raw_filename(key, settings.language)
    if not path.exists():
        pytest.skip(f"falta {path.name}: ejecuta python -m ingest.download")
    return path


@pytest.mark.parametrize("key", list(CORPUS))
def test_file_matches_manifest_hash(key):
    manifest = json.loads((RAW / "manifest.json").read_text("utf-8"))
    digest = hashlib.sha256(raw_path(key).read_bytes()).hexdigest()
    assert digest == manifest[key]["sha256"]


@pytest.mark.parametrize("key", list(CORPUS))
def test_parser_finds_every_article_and_annex(key):
    articles = parse_html(raw_path(key).read_text("utf-8"), key)
    assert count_problems(key, CORPUS[key], articles) == []
    numbers = [int(a.number) for a in articles if a.kind == "articulo"]
    assert numbers == list(range(1, CORPUS[key]["expected_articles"] + 1))
    assert all(a.title and a.chapter for a in articles)


def test_chunks_have_unique_ids_and_respect_size_limit():
    ids = []
    for key in CORPUS:
        for article in parse_html(raw_path(key).read_text("utf-8"), key):
            for c in chunk_article(article, settings.max_chunk_chars):
                assert len(c.text) <= settings.max_chunk_chars
                ids.append(c.id)
    assert len(ids) == len(set(ids))


def test_annex_iii_with_high_risk_uses_is_present():
    articles = parse_html(raw_path("ai-act").read_text("utf-8"), "ai-act")
    annex3 = next(a for a in articles if a.kind == "anexo" and a.number == "III")
    assert "Biometría" in annex3.text and "Educación" in annex3.text


def test_count_problems_reports_mismatches():
    articles = [Article("rgpd", str(i), "c") for i in range(1, 99)]  # faltan 1 artículo
    problems = count_problems("rgpd", CORPUS["rgpd"], articles)
    assert len(problems) == 1 and "98" in problems[0] and "99" in problems[0]
    annex = [Article("rgpd", "I", "c", kind="anexo")]
    assert any("anexo" in p for p in count_problems("rgpd", CORPUS["rgpd"], annex))
