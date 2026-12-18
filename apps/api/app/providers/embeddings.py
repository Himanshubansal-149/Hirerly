"""Text embeddings interface: a local open-source model (default) or a fake for tests.

The local model (BAAI/bge-small-en-v1.5, 384 dimensions) runs inside the API process via
fastembed/ONNX: free, no API key, and resume text never leaves our server. It is downloaded
(~130 MB) on first use and cached.
"""

import hashlib
import math
import re
import threading
from functools import lru_cache
from typing import Protocol

from app.core.config import get_settings

EMBEDDING_DIM = 384  # must match the vector(384) columns in the database
MAX_CHARS = 8000  # the model only reads ~512 tokens anyway


class EmbeddingClient(Protocol):
    dim: int

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Blocking (CPU-bound): call from a thread pool. Returns unit-length vectors."""
        ...


def _normalise(v: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / norm for x in v]


class LocalEmbeddings:
    dim = EMBEDDING_DIM

    def __init__(self, model_name: str) -> None:
        self._model_name = model_name
        self._model = None
        self._lock = threading.Lock()

    def _load(self):
        with self._lock:
            if self._model is None:
                from fastembed import TextEmbedding  # imported lazily: heavy

                self._model = TextEmbedding(self._model_name)
        return self._model

    def embed(self, texts: list[str]) -> list[list[float]]:
        model = self._load()
        vectors = [list(map(float, v)) for v in model.embed([t[:MAX_CHARS] for t in texts])]
        if vectors and len(vectors[0]) != self.dim:
            raise RuntimeError(
                f"embedding model returns {len(vectors[0])} dims, expected {self.dim}"
            )
        return [_normalise(v) for v in vectors]


class FakeEmbeddings:
    """Hashed bag of words: texts sharing words get similar vectors. Deterministic."""

    dim = EMBEDDING_DIM

    def embed(self, texts: list[str]) -> list[list[float]]:
        out = []
        for text in texts:
            v = [0.0] * self.dim
            for word in re.findall(r"[a-z0-9+#.]+", text.lower()):
                h = int(hashlib.md5(word.encode()).hexdigest(), 16)  # noqa: S324 - not security
                v[h % self.dim] += 1.0
            out.append(_normalise(v))
        return out


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=False))


@lru_cache
def get_embedder() -> EmbeddingClient:
    s = get_settings()
    if s.embeddings_provider == "fake":
        return FakeEmbeddings()
    return LocalEmbeddings(s.embeddings_model)
