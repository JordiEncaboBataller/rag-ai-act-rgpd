import json
from dataclasses import dataclass

import faiss
import numpy as np

from app.config import Settings
from app.embeddings import Embedder


@dataclass
class Hit:
    chunk: dict
    score: float


class Retriever:
    def __init__(self, settings: Settings):
        idx = settings.index_dir
        if not (idx / "faiss.index").exists():
            raise FileNotFoundError(
                f"No hay índice en {idx}. Ejecuta: python -m ingest.build_index"
            )
        self.index = faiss.deserialize_index(
            np.frombuffer((idx / "faiss.index").read_bytes(), dtype="uint8")
        )
        self.chunks = [
            json.loads(line) for line in (idx / "chunks.jsonl").read_text("utf-8").splitlines()
        ]
        self.meta = json.loads((idx / "meta.json").read_text("utf-8"))
        # Se usa el mismo modelo con el que se construyó el índice
        self.embedder = Embedder(self.meta["embedding_model"])

    def search(self, question: str, k: int) -> list[Hit]:
        scores, ids = self.index.search(self.embedder.encode_query(question), k)
        return [
            Hit(self.chunks[i], float(s)) for s, i in zip(scores[0], ids[0], strict=True) if i >= 0
        ]
