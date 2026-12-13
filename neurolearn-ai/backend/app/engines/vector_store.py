"""Vector search engine over knowledge entries.

* PostgreSQL: pgvector cosine distance (`<=>`) executed in the database.
* SQLite / other: an in-process NumPy index (normalized matrix, cosine = dot product) that is
  rebuilt lazily whenever knowledge changes.
"""
from __future__ import annotations

import threading

import numpy as np
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.db.models import KnowledgeEntry

_lock = threading.Lock()
_version = 0
_cache: dict = {"version": -1, "model": None, "ids": None, "matrix": None, "cats": None}


def invalidate() -> None:
    global _version
    with _lock:
        _version += 1


def _load_index(db: Session, model_name: str):
    with _lock:
        if _cache["version"] == _version and _cache["model"] == model_name:
            return _cache["ids"], _cache["matrix"], _cache["cats"]
        version = _version
    rows = db.execute(
        select(KnowledgeEntry.id, KnowledgeEntry.embedding, KnowledgeEntry.category).where(
            KnowledgeEntry.embedding_model == model_name, KnowledgeEntry.embedding.is_not(None)
        )
    ).all()
    if rows:
        ids = np.array([r[0] for r in rows], dtype=np.int64)
        matrix = np.vstack([np.asarray(r[1], dtype=np.float32) for r in rows])
        norms = np.linalg.norm(matrix, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        matrix = matrix / norms
        cats = np.array([r[2] or "" for r in rows], dtype=object)
    else:
        ids, matrix, cats = np.zeros(0, dtype=np.int64), None, np.zeros(0, dtype=object)
    with _lock:
        _cache.update(version=version, model=model_name, ids=ids, matrix=matrix, cats=cats)
    return ids, matrix, cats


def search(
    db: Session,
    query_vec: np.ndarray,
    model_name: str,
    top_k: int = 5,
    category: str | None = None,
    min_score: float = 0.0,
) -> list[tuple[KnowledgeEntry, float]]:
    q = np.asarray(query_vec, dtype=np.float32)
    qn = np.linalg.norm(q)
    if qn == 0:
        return []
    q = q / qn

    if db.bind is not None and db.bind.dialect.name == "postgresql":
        sql = (
            "SELECT id, 1 - (embedding <=> CAST(:q AS vector)) AS score FROM knowledge_entries "
            "WHERE embedding_model = :m AND embedding IS NOT NULL"
            + (" AND category = :c" if category else "")
            + " ORDER BY embedding <=> CAST(:q AS vector) LIMIT :k"
        )
        params = {"q": "[" + ",".join(f"{x:.7g}" for x in q) + "]", "m": model_name, "k": top_k}
        if category:
            params["c"] = category
        hits = [(int(r[0]), float(r[1])) for r in db.execute(text(sql), params).all()]
    else:
        ids, matrix, cats = _load_index(db, model_name)
        if matrix is None or len(ids) == 0:
            return []
        scores = matrix @ q
        if category:
            scores = np.where(cats == category, scores, -1.0)
        k = min(top_k, len(ids))
        top = np.argpartition(-scores, k - 1)[:k]
        top = top[np.argsort(-scores[top])]
        hits = [(int(ids[i]), float(scores[i])) for i in top if scores[i] > -1.0]

    hits = [h for h in hits if h[1] >= min_score]
    if not hits:
        return []
    entries = {e.id: e for e in db.scalars(select(KnowledgeEntry).where(KnowledgeEntry.id.in_([h[0] for h in hits])))}
    return [(entries[i], s) for i, s in hits if i in entries]


def max_similarity(db: Session, vec: np.ndarray, model_name: str) -> tuple[int | None, float]:
    res = search(db, vec, model_name, top_k=1)
    if not res:
        return None, 0.0
    return res[0][0].id, res[0][1]
