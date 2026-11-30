"""Lee los HTML, trocea y construye el índice FAISS con sus metadatos.

Uso: python -m ingest.build_index [--only ai-act] [--no-strict]

Por defecto falla (sin escribir el índice) si el recuento de artículos o anexos no coincide
con el oficial: casi siempre significa que el parser ha dejado de entender el HTML.
"""

import argparse
import json
from datetime import UTC, datetime

import faiss

from app.config import settings
from app.embeddings import Embedder
from ingest.chunk import chunk_article
from ingest.corpus import CORPUS, raw_filename
from ingest.parse import Article, parse_html


def count_problems(key: str, doc: dict, articles: list[Article]) -> list[str]:
    """Compara lo extraído con el recuento oficial de artículos y anexos."""
    found = {
        "articulo": sum(a.kind == "articulo" for a in articles),
        "anexo": sum(a.kind == "anexo" for a in articles),
    }
    expected = {"articulo": doc["expected_articles"], "anexo": doc.get("expected_annexes", 0)}
    names = {"articulo": "artículos", "anexo": "anexos"}
    return [
        f"[{key}] {found[kind]} {names[kind]} extraídos, se esperaban {expected[kind]}"
        for kind in expected
        if found[kind] != expected[kind]
    ]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", choices=list(CORPUS), help="indexar solo un reglamento")
    parser.add_argument(
        "--no-strict", action="store_true", help="continuar aunque el recuento no cuadre"
    )
    args = parser.parse_args()

    chunks = []
    problems: list[str] = []
    for key, doc in CORPUS.items():
        if args.only and key != args.only:
            continue
        path = settings.raw_dir / raw_filename(key, settings.language)
        if not path.exists():
            raise SystemExit(f"Falta {path}. Ejecuta antes: python -m ingest.download")
        articles = parse_html(path.read_text(encoding="utf-8"), key)
        n_chunks = 0
        for article in articles:
            pieces = chunk_article(article, settings.max_chunk_chars)
            chunks.extend(pieces)
            n_chunks += len(pieces)
        n_annexes = sum(a.kind == "anexo" for a in articles)
        print(
            f"[{key}] {len(articles) - n_annexes} artículos, {n_annexes} anexos, {n_chunks} trozos"
        )
        problems.extend(count_problems(key, doc, articles))

    if problems:
        for problem in problems:
            print(f"REVISAR {problem}")
        if not args.no_strict:
            raise SystemExit("Índice no guardado: el recuento no cuadra (--no-strict para forzar).")

    embedder = Embedder(settings.embedding_model)
    vectors = embedder.encode_passages([c.embed_text for c in chunks])
    index = faiss.IndexFlatIP(vectors.shape[1])  # producto interno = coseno (vectores normalizados)
    index.add(vectors)

    settings.index_dir.mkdir(parents=True, exist_ok=True)
    (settings.index_dir / "faiss.index").write_bytes(faiss.serialize_index(index).tobytes())
    with open(settings.index_dir / "chunks.jsonl", "w", encoding="utf-8") as f:
        for c in chunks:
            f.write(json.dumps(c.to_dict(), ensure_ascii=False) + "\n")

    manifest_path = settings.raw_dir / "manifest.json"
    meta = {
        "embedding_model": settings.embedding_model,
        "n_chunks": len(chunks),
        "max_chunk_chars": settings.max_chunk_chars,
        "built_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "corpus": json.loads(manifest_path.read_text()) if manifest_path.exists() else {},
    }
    (settings.index_dir / "meta.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False) + "\n"
    )
    print(f"Índice con {len(chunks)} trozos en {settings.index_dir}")


if __name__ == "__main__":
    main()
