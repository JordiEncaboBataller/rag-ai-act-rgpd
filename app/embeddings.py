"""Embeddings locales. Los modelos e5 necesitan los prefijos 'query: ' y 'passage: '."""

import numpy as np


class Embedder:
    def __init__(self, model_name: str):
        from sentence_transformers import SentenceTransformer

        self.model_name = model_name
        self.model = SentenceTransformer(model_name)
        self._e5 = "e5" in model_name.lower()

    def _prep(self, texts: list[str], kind: str) -> list[str]:
        return [f"{kind}: {t}" for t in texts] if self._e5 else texts

    def encode_passages(self, texts: list[str]) -> np.ndarray:
        vecs = self.model.encode(
            self._prep(texts, "passage"),
            batch_size=32,
            normalize_embeddings=True,
            show_progress_bar=True,
        )
        return np.asarray(vecs, dtype="float32")

    def encode_query(self, text: str) -> np.ndarray:
        vec = self.model.encode(self._prep([text], "query"), normalize_embeddings=True)
        return np.asarray(vec, dtype="float32")
