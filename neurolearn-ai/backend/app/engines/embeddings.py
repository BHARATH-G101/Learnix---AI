"""Text embedding backends.

* ``sentence-transformers`` - neural semantic embeddings (all-MiniLM-L6-v2, 384-d). Requires PyTorch.
* ``hashing`` - stateless feature-hashing embeddings over word uni/bi-grams and character
  n-grams (scikit-learn ``HashingVectorizer``). Captures lexical / sub-word similarity only, but it
  is deterministic, needs no downloads and never changes after fitting, so stored vectors stay valid.

``auto`` uses Sentence Transformers if it can be imported and loaded, otherwise hashing.
Every stored vector records the embedder name so the index can be rebuilt after switching.
"""
from __future__ import annotations

import logging
import threading

import numpy as np
from sklearn.feature_extraction.text import HashingVectorizer

from app.core.config import get_settings

log = logging.getLogger("learnix.embeddings")


class Embedder:
    name: str
    dim: int
    semantic: bool

    def embed(self, texts: list[str]) -> np.ndarray:  # pragma: no cover - interface
        raise NotImplementedError

    def embed_one(self, text: str) -> np.ndarray:
        return self.embed([text])[0]


class HashingEmbedder(Embedder):
    semantic = False

    def __init__(self, dim: int = 1024) -> None:
        self.dim = dim
        self.name = f"hashing-{dim}-v1"
        self._word = HashingVectorizer(
            n_features=dim, ngram_range=(1, 2), stop_words="english", alternate_sign=False,
            norm=None, lowercase=True, token_pattern=r"(?u)\b[a-zA-Z][a-zA-Z0-9]+\b",
        )
        self._char = HashingVectorizer(
            n_features=dim, analyzer="char_wb", ngram_range=(4, 5), alternate_sign=False, norm=None, lowercase=True,
        )

    def embed(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        w = self._word.transform(texts).toarray()
        c = self._char.transform(texts).toarray()
        w = np.log1p(w)
        c = np.log1p(c)
        v = 0.75 * _l2(w) + 0.25 * _l2(c)
        return _l2(v).astype(np.float32)


class SentenceTransformerEmbedder(Embedder):
    semantic = True

    def __init__(self, model_name: str) -> None:
        from sentence_transformers import SentenceTransformer  # type: ignore

        self._model = SentenceTransformer(model_name)
        self.dim = int(self._model.get_sentence_embedding_dimension())
        self.name = f"st:{model_name.split('/')[-1]}"

    def embed(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        v = self._model.encode(texts, batch_size=32, normalize_embeddings=True, show_progress_bar=False)
        return np.asarray(v, dtype=np.float32)


def _l2(m: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(m, axis=1, keepdims=True)
    n[n == 0] = 1.0
    return m / n


_lock = threading.Lock()
_instance: Embedder | None = None
_load_error: str | None = None


def get_embedder() -> Embedder:
    global _instance, _load_error
    if _instance is not None:
        return _instance
    with _lock:
        if _instance is not None:
            return _instance
        s = get_settings()
        backend = s.embedding_backend.lower()
        if backend in ("auto", "sentence-transformers"):
            try:
                _instance = SentenceTransformerEmbedder(s.embedding_model)
                log.info("Using Sentence Transformers embeddings (%s)", _instance.name)
                return _instance
            except Exception as exc:  # ImportError, blocked DLLs, no network for model download...
                _load_error = f"{type(exc).__name__}: {exc}"[:300]
                if backend == "sentence-transformers":
                    log.error("Sentence Transformers requested but unavailable: %s", _load_error)
                else:
                    log.info("Sentence Transformers unavailable, falling back to hashing embeddings")
        _instance = HashingEmbedder(s.hashing_dim)
        return _instance


def embedder_status() -> dict:
    e = get_embedder()
    return {"name": e.name, "dimension": e.dim, "semantic": e.semantic, "fallback_reason": _load_error}


def cosine(a: np.ndarray, b: np.ndarray) -> float:
    na, nb = np.linalg.norm(a), np.linalg.norm(b)
    if na == 0 or nb == 0:
        return 0.0
    return float(np.dot(a, b) / (na * nb))
