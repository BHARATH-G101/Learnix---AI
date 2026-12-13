"""Continuous knowledge acquisition pipeline.

accept -> extract -> clean -> NLP analysis -> chunk -> embed -> de-duplicate -> store -> index
"""
from __future__ import annotations

import hashlib
import logging
import re
import time
from datetime import datetime, timezone

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.paths import resolve_stored
from app.core.database import SessionLocal
from app.db.models import Document, KnowledgeEntry
from app.engines import vector_store
from app.engines.acquisition.chunker import chunk_text
from app.engines.acquisition.extractors import ExtractionError, extract
from app.engines.embeddings import get_embedder
from app.engines.nlp.classify import category_from_vector
from app.engines.nlp.keywords import extract_keywords
from app.engines.nlp.ner import extract_entities
from app.engines.nlp.summarize import summarize
from app.engines.nlp.text import clean_text
from app.services.logs import record_activity

log = logging.getLogger("learnix.acquisition")


def content_hash(text: str) -> str:
    norm = re.sub(r"\s+", " ", text.lower()).strip()
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()


def _set_status(db: Session, doc: Document, status: str) -> None:
    doc.status = status
    db.commit()


def process_document(document_id: int) -> None:
    """Run the pipeline for one document. Opens its own DB session (safe for background tasks)."""
    db = SessionLocal()
    try:
        _process(db, document_id)
    finally:
        db.close()


def _process(db: Session, document_id: int) -> None:
    s = get_settings()
    doc = db.get(Document, document_id)
    if doc is None:
        return
    t0 = time.perf_counter()
    try:
        _set_status(db, doc, "extracting")
        raw = resolve_stored(doc.stored_path).read_bytes() if doc.stored_path else b""
        text = clean_text(extract(doc.source_type if doc.source_type != "manual" else "txt", raw, doc.title))
        if len(text.split()) < 3:
            raise ExtractionError("Not enough text content to learn from (minimum 3 words)")

        h = content_hash(text)
        dup = db.scalar(
            select(Document).where(Document.content_hash == h, Document.id != doc.id, Document.status == "completed")
        )
        doc.content_hash = h
        doc.word_count = len(text.split())
        if dup is not None:
            doc.status = "duplicate"
            doc.error = f"Identical content already exists in document #{dup.id} ('{dup.title}')"
            doc.processed_at = datetime.now(timezone.utc)
            db.commit()
            record_activity(db, "document_processed", f"Skipped duplicate document '{doc.title}'",
                            level="warning", details={"document_id": doc.id, "duplicate_of": dup.id},
                            user_id=doc.uploaded_by)
            return

        _set_status(db, doc, "analyzing")
        summary = summarize(text[:60_000], max_sentences=4)
        doc.summary = summary["summary"][:4000]
        doc.keywords = extract_keywords(text[:60_000], top_n=15)
        doc.entities = extract_entities(text[:60_000], limit=40)

        _set_status(db, doc, "embedding")
        chunks = chunk_text(text, s.chunk_size_words, s.chunk_overlap_words)
        emb = get_embedder()
        vectors = emb.embed(chunks) if chunks else np.zeros((0, emb.dim), dtype=np.float32)

        existing_hashes = set(db.scalars(select(KnowledgeEntry.content_hash)))
        accepted_vecs: list[np.ndarray] = []
        stored = dups = 0
        categories: dict[str, int] = {}
        for idx, (chunk, vec) in enumerate(zip(chunks, vectors)):
            ch = content_hash(chunk)
            if ch in existing_hashes:
                dups += 1
                continue
            _, best = vector_store.max_similarity(db, vec, emb.name)
            if accepted_vecs:
                best = max(best, float(np.max(np.vstack(accepted_vecs) @ vec)))
            if best >= s.near_duplicate_threshold:
                dups += 1
                continue
            cat = category_from_vector(vec, chunk)
            categories[cat] = categories.get(cat, 0) + 1
            kws = [k["keyword"] for k in extract_keywords(chunk, top_n=6)]
            title = f"{doc.title} - part {idx + 1}" if len(chunks) > 1 else doc.title
            db.add(KnowledgeEntry(
                document_id=doc.id, chunk_index=idx, title=title[:300], content=chunk, category=cat,
                keywords=kws, embedding=vec, embedding_model=emb.name, content_hash=ch,
                updated_by=doc.uploaded_by,
            ))
            existing_hashes.add(ch)
            accepted_vecs.append(vec)
            stored += 1

        doc.chunk_count = stored
        doc.duplicate_chunks = dups
        doc.category = max(categories, key=categories.get) if categories else "General"
        doc.status = "completed"
        doc.error = None
        doc.processed_at = datetime.now(timezone.utc)
        db.commit()
        vector_store.invalidate()

        elapsed = round(time.perf_counter() - t0, 2)
        record_activity(db, "document_processed",
                        f"Processed '{doc.title}' ({doc.source_type.upper()}, {doc.word_count} words) in {elapsed}s",
                        details={"document_id": doc.id, "chunks": len(chunks), "seconds": elapsed},
                        user_id=doc.uploaded_by, commit=False)
        record_activity(db, "knowledge_acquired",
                        f"Learned {stored} new knowledge entries from '{doc.title}'"
                        + (f" ({dups} duplicate chunks skipped)" if dups else ""),
                        details={"document_id": doc.id, "entries": stored, "duplicates": dups,
                                 "category": doc.category, "embedder": emb.name},
                        user_id=doc.uploaded_by)
    except Exception as exc:
        db.rollback()
        doc = db.get(Document, document_id)
        msg = str(exc) if isinstance(exc, ExtractionError) else f"Processing failed: {type(exc).__name__}: {exc}"
        if not isinstance(exc, ExtractionError):
            log.exception("Document %s failed", document_id)
        if doc is not None:
            doc.status = "failed"
            doc.error = msg[:2000]
            doc.processed_at = datetime.now(timezone.utc)
            db.commit()
        record_activity(db, "error", f"Failed to process '{doc.title if doc else document_id}': {msg}",
                        level="error", details={"document_id": document_id},
                        user_id=doc.uploaded_by if doc else None)


def reembed_entry(entry: KnowledgeEntry) -> None:
    emb = get_embedder()
    vec = emb.embed_one(entry.content)
    entry.embedding = vec
    entry.embedding_model = emb.name
    entry.content_hash = content_hash(entry.content)
    entry.keywords = [k["keyword"] for k in extract_keywords(entry.content, top_n=6)]


def reindex_all(db: Session, batch: int = 64) -> int:
    """Re-embed every knowledge entry with the current embedder (explicit re-indexing)."""
    emb = get_embedder()
    ids = list(db.scalars(select(KnowledgeEntry.id).order_by(KnowledgeEntry.id)))
    for i in range(0, len(ids), batch):
        entries = list(db.scalars(select(KnowledgeEntry).where(KnowledgeEntry.id.in_(ids[i:i + batch]))))
        vecs = emb.embed([e.content for e in entries])
        for e, v in zip(entries, vecs):
            e.embedding = v
            e.embedding_model = emb.name
        db.commit()
    vector_store.invalidate()
    return len(ids)
