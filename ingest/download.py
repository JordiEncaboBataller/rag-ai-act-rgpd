"""Descarga los textos oficiales de EUR-Lex y anota versión (hash) y fecha.

Uso: python -m ingest.download [--force]

EUR-Lex a veces bloquea descargas automáticas. Si falla, abre la URL que se muestra,
guarda la página como HTML en data/raw/<nombre>.html y vuelve a ejecutar el script
para que registre el hash y la fecha en el manifiesto.
"""

import argparse
import hashlib
import json
from datetime import UTC, datetime

import httpx

from app.config import settings
from ingest.corpus import CORPUS, eurlex_url, raw_filename

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; rag-ai-act-rgpd portfolio project)"}
MIN_BYTES = 100_000  # un reglamento completo pesa mucho más; menos suele ser una página de bloqueo


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true", help="volver a descargar")
    args = parser.parse_args()

    settings.raw_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = settings.raw_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}

    for key, doc in CORPUS.items():
        path = settings.raw_dir / raw_filename(key, settings.language)
        url = eurlex_url(doc["celex"], settings.language)
        source = "eur-lex"

        if path.exists() and not args.force:
            print(f"[{key}] ya existe {path.name}, se conserva (--force para descargar de nuevo)")
            source = manifest.get(key, {}).get("source", "manual")
        else:
            try:
                resp = httpx.get(url, headers=HEADERS, follow_redirects=True, timeout=60)
                resp.raise_for_status()
                if len(resp.content) < MIN_BYTES:
                    raise ValueError(f"respuesta de solo {len(resp.content)} bytes")
                path.write_bytes(resp.content)
                print(f"[{key}] descargado ({len(resp.content) / 1e6:.1f} MB)")
            except (httpx.HTTPError, ValueError) as exc:
                print(f"[{key}] FALLO la descarga: {exc}")
                print(f"        Abre {url}")
                print(f"        y guarda la página como HTML en {path}")
                continue

        data = path.read_bytes()
        prev = manifest.get(key, {})
        same = prev.get("sha256") == hashlib.sha256(data).hexdigest()
        manifest[key] = {
            "regulation": doc["official"],
            "celex": doc["celex"],
            "language": settings.language,
            "url": url,
            "file": path.name,
            "sha256": hashlib.sha256(data).hexdigest(),
            "bytes": len(data),
            "retrieved_at": prev["retrieved_at"]
            if same and "retrieved_at" in prev
            else datetime.now(UTC).strftime("%Y-%m-%d"),
            "source": source,
        }

    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
    print(f"Manifiesto en {manifest_path}")


if __name__ == "__main__":
    main()
