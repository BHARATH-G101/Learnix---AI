"""Hybrid retrieval: vector similarity re-ranked with keyword overlap."""
from __future__ import annotations

import re

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import KnowledgeEntry
from app.engines import vector_store
from app.engines.embeddings import get_embedder
from app.engines.nlp.text import remove_stopwords, stem, tokenize

_FOLLOWUP = re.compile(r"\b(it|its|this|that|these|those|they|them|their|he|she|more|explain|elaborate|why|how so|and)\b", re.I)


def build_query(question: str, history: list[tuple[str, str]]) -> str:
    """Add the previous user turn for short or referential follow-up questions."""
    prev_user = [c for r, c in history if r == "user"]
    if prev_user and (len(question.split()) <= 6 or _FOLLOWUP.search(question)):
        return f"{prev_user[-1]} {question}"
    return question


def keyword_overlap(query: str, text: str) -> float:
    q = {stem(t) for t in remove_stopwords(tokenize(query))}
    if not q:
        return 0.0
    d = {stem(t) for t in remove_stopwords(tokenize(text))}
    return len(q & d) / len(q)


def retrieve(db: Session, query: str, top_k: int | None = None, category: str | None = None,
             min_score: float | None = None) -> list[dict]:
    s = get_settings()
    k = top_k or s.rag_top_k
    floor = s.rag_min_score if min_score is None else min_score
    emb = get_embedder()
    qv = emb.embed_one(query)
    candidates = vector_store.search(db, qv, emb.name, top_k=k * 4, category=category)
    results = []
    for entry, vscore in candidates:
        kw = keyword_overlap(query, entry.content + " " + entry.title)
        score = 0.7 * vscore + 0.3 * kw
        results.append({"entry": entry, "score": score, "vector_score": vscore, "keyword_score": kw})
    results.sort(key=lambda r: r["score"], reverse=True)
    return [r for r in results if r["score"] >= floor][:k]


def source_payload(r: dict, rank: int) -> dict:
    e: KnowledgeEntry = r["entry"]
    return {
        "rank": rank,
        "entry_id": e.id,
        "document_id": e.document_id,
        "title": e.title,
        "category": e.category,
        "score": round(r["score"], 4),
        "vector_score": round(r["vector_score"], 4),
        "keyword_score": round(r["keyword_score"], 4),
        "excerpt": e.content[:400] + ("..." if len(e.content) > 400 else ""),
    }
