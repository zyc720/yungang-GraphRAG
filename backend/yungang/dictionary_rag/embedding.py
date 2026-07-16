"""BGE-M3 embedding adapter."""

from __future__ import annotations

from typing import Protocol, Sequence

import numpy as np


class Embedder(Protocol):
    model_name: str

    def encode(self, texts: Sequence[str], *, batch_size: int, show_progress: bool) -> np.ndarray: ...


class BGEM3Embedder:
    """Dense BGE-M3 embeddings through sentence-transformers."""

    def __init__(self, model_name: str, device: str | None = None, max_seq_length: int = 1024):
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise RuntimeError("使用BGE-M3需要安装sentence-transformers") from exc

        self.model_name = model_name
        self._model = SentenceTransformer(model_name, device=device)
        self._model.max_seq_length = max_seq_length

    def encode(self, texts: Sequence[str], *, batch_size: int = 16, show_progress: bool = False) -> np.ndarray:
        vectors = self._model.encode(
            list(texts),
            batch_size=batch_size,
            show_progress_bar=show_progress,
            normalize_embeddings=True,
            convert_to_numpy=True,
        )
        return np.asarray(vectors, dtype=np.float32)
