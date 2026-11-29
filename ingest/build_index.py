"""Lee los HTML, trocea y construye el índice FAISS con sus metadatos.

Uso: python -m ingest.build_index [--only ai-act]
"""

import argparse
import json
from datetime import UTC, datetime

import faiss

from app.config import settings
from app.embeddings import Embedder
from ingest.chunk import chunk_article
from ingest.corpus import CORPUS, raw_filename
from ingest.parse import parse_html


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", choices=list(CORPUS), help="indexar solo un reglamento")
    args = parser.parse_args()

    chunks = []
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
        flag = "" if len(articles) == doc["expected_articles"] else "  <-- REVISAR"
        print(
            f"[{key}] {len(articles)} artículos (esperados {doc['expected_articles']}), "
            f"{n_chunks} trozos{flag}"
        )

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
