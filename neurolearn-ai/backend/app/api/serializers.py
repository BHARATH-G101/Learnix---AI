"""Model -> JSON serializers."""
from __future__ import annotations

from app.db.models import Dataset, Document, KnowledgeEntry, MLModel, PredictionRun


def iso(dt):
    return dt.isoformat() if dt else None


def document_out(d: Document) -> dict:
    return {
        "id": d.id, "title": d.title, "source_type": d.source_type, "filename": d.filename,
        "size_bytes": d.size_bytes, "status": d.status, "error": d.error, "category": d.category,
        "summary": d.summary, "keywords": d.keywords or [], "entities": d.entities or [],
        "word_count": d.word_count, "chunk_count": d.chunk_count, "duplicate_chunks": d.duplicate_chunks,
        "uploaded_by": d.uploaded_by, "created_at": iso(d.created_at), "processed_at": iso(d.processed_at),
    }


def entry_out(e: KnowledgeEntry, full: bool = True) -> dict:
    return {
        "id": e.id, "document_id": e.document_id, "document_title": e.document.title if e.document else None,
        "source_type": e.document.source_type if e.document else None, "chunk_index": e.chunk_index,
        "title": e.title, "content": e.content if full else e.content[:300], "category": e.category,
        "keywords": e.keywords or [], "embedding_model": e.embedding_model, "version": e.version,
        "created_at": iso(e.created_at), "updated_at": iso(e.updated_at),
    }


def dataset_out(d: Dataset) -> dict:
    return {"id": d.id, "name": d.name, "filename": d.filename, "rows": d.rows, "profile": d.profile,
            "uploaded_by": d.uploaded_by, "created_at": iso(d.created_at)}


def model_out(m: MLModel, include_heavy: bool = True) -> dict:
    metrics = m.metrics or {}
    if not include_heavy:
        metrics = {k: v for k, v in metrics.items()
                   if k not in ("projection", "actual_vs_predicted", "history", "test_predictions", "forecast",
                                "top_anomalies", "score_distribution", "confusion_matrix", "cluster_profiles")}
    return {"id": m.id, "name": m.name, "dataset_id": m.dataset_id, "task": m.task, "algorithm": m.algorithm,
            "target": m.target, "features": m.features or [], "params": m.params or {}, "metrics": metrics,
            "status": m.status, "error": m.error, "training_seconds": m.training_seconds,
            "created_by": m.created_by, "created_at": iso(m.created_at)}


def prediction_out(p: PredictionRun, include_results: bool = True) -> dict:
    out = {"id": p.id, "model_id": p.model_id, "input_rows": p.input_rows, "summary": p.summary,
           "created_by": p.created_by, "created_at": iso(p.created_at)}
    if include_results:
        out["results"] = p.results
    return out
