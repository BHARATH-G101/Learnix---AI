"""Dashboard statistics, learning activity, audit log and system health."""
from __future__ import annotations

import platform
import shutil
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import __version__
from app.api.serializers import iso
from app.core.config import get_settings
from app.core.database import check_db, get_db
from app.core.deps import get_current_user, require_admin
from app.db.models import (ActivityLog, AuditLog, Document, KnowledgeEntry, Message, MLModel, NLPAnalysis,
                           PredictionRun, User)
from app.engines.embeddings import embedder_status
from app.engines.nlp.ner import engine_name
from app.core.storage import storage_status
from app.engines.rag.llm import provider_status

router = APIRouter(prefix="/api", tags=["insights"])
STARTED = time.time()


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _health(db: Session) -> dict:
    s = get_settings()
    usage = shutil.disk_usage(s.data_dir)
    day_ago = datetime.now(timezone.utc) - timedelta(days=1)
    return {
        "google_signin": bool((s.google_client_id or "").strip()),
        "storage": storage_status(),
        "status": "ok" if check_db() else "degraded",
        "version": __version__,
        "database": {"ok": check_db(), "dialect": db.bind.dialect.name if db.bind else "unknown",
                     "vector_search": "pgvector" if db.bind and db.bind.dialect.name == "postgresql" else "numpy-index"},
        "embeddings": embedder_status(),
        "llm": provider_status(),
        "ner_engine": engine_name(),
        "queue": {"processing": db.scalar(select(func.count(Document.id)).where(
            Document.status.in_(["pending", "extracting", "analyzing", "embedding"]))) or 0},
        "errors_24h": db.scalar(select(func.count(ActivityLog.id)).where(
            ActivityLog.level == "error", ActivityLog.created_at >= day_ago)) or 0,
        "disk": {"free_gb": round(usage.free / 1e9, 1), "total_gb": round(usage.total / 1e9, 1)},
        "uptime_seconds": int(time.time() - STARTED),
        "python": platform.python_version(),
    }


@router.get("/health")
def health():
    return {"status": "ok" if check_db() else "degraded", "version": __version__}


@router.get("/system/status")
def system_status(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _health(db)


@router.get("/dashboard")
def dashboard(days: int = Query(30, ge=7, le=365), _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    count = lambda stmt: db.scalar(stmt) or 0  # noqa: E731
    now = datetime.now(timezone.utc)
    start = (now - timedelta(days=days - 1)).replace(hour=0, minute=0, second=0, microsecond=0)

    totals = {
        "knowledge_entries": count(select(func.count(KnowledgeEntry.id))),
        "documents_processed": count(select(func.count(Document.id)).where(Document.status == "completed")),
        "documents_total": count(select(func.count(Document.id))),
        "learning_activities": count(select(func.count(ActivityLog.id))),
        "ai_interactions": count(select(func.count(Message.id)).where(Message.role == "assistant")),
        "nlp_analyses": count(select(func.count(NLPAnalysis.id))),
        "models_trained": count(select(func.count(MLModel.id)).where(MLModel.status == "ready")),
        "prediction_runs": count(select(func.count(PredictionRun.id))),
        "predictions_made": count(select(func.coalesce(func.sum(PredictionRun.input_rows), 0))),
    }
    fb = dict(db.execute(select(Message.feedback, func.count()).where(Message.feedback.is_not(None))
                         .group_by(Message.feedback)).all())
    totals["feedback_helpful"] = fb.get(1, 0)
    totals["feedback_unhelpful"] = fb.get(-1, 0)

    # Knowledge growth (cumulative entries per day)
    before = count(select(func.count(KnowledgeEntry.id)).where(KnowledgeEntry.created_at < start))
    per_day: Counter = Counter()
    for (ts,) in db.execute(select(KnowledgeEntry.created_at).where(KnowledgeEntry.created_at >= start)):
        per_day[_aware(ts).date()] += 1
    act_day: defaultdict = defaultdict(Counter)
    for t, ts in db.execute(select(ActivityLog.type, ActivityLog.created_at).where(ActivityLog.created_at >= start)):
        act_day[_aware(ts).date()][t] += 1
    growth, running = [], before
    for i in range(days):
        d = (start + timedelta(days=i)).date()
        running += per_day[d]
        a = act_day[d]
        growth.append({"date": d.isoformat(), "new_entries": per_day[d], "total_entries": running,
                       "documents": a["document_processed"], "trainings": a["model_trained"],
                       "predictions": a["prediction"], "nlp": a["nlp_analysis"]})

    categories = [{"name": c or "General", "count": n} for c, n in db.execute(
        select(KnowledgeEntry.category, func.count()).group_by(KnowledgeEntry.category)
        .order_by(func.count().desc())).all()]
    sources = [{"name": t, "count": n} for t, n in db.execute(
        select(Document.source_type, func.count()).where(Document.status == "completed")
        .group_by(Document.source_type)).all()]
    task_counts = [{"name": t, "count": n} for t, n in db.execute(
        select(MLModel.task, func.count()).where(MLModel.status == "ready").group_by(MLModel.task)).all()]
    recent = db.scalars(select(ActivityLog).order_by(ActivityLog.created_at.desc(), ActivityLog.id.desc()).limit(10))
    return {
        "totals": totals, "growth": growth, "categories": categories, "sources": sources,
        "model_tasks": task_counts,
        "recent_activity": [_act(a) for a in recent],
        "health": _health(db),
    }


def _act(a: ActivityLog) -> dict:
    return {"id": a.id, "type": a.type, "message": a.message, "level": a.level, "details": a.details,
            "user_id": a.user_id, "created_at": iso(a.created_at)}


@router.get("/activity")
def activity(type: str | None = None, level: str | None = None, limit: int = Query(50, ge=1, le=500),
             offset: int = Query(0, ge=0), _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    stmt = select(ActivityLog)
    if type:
        stmt = stmt.where(ActivityLog.type == type)
    if level:
        stmt = stmt.where(ActivityLog.level == level)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(ActivityLog.created_at.desc(), ActivityLog.id.desc()).limit(limit).offset(offset))
    summary = dict(db.execute(select(ActivityLog.type, func.count()).group_by(ActivityLog.type)).all())
    return {"total": total, "summary": summary, "items": [_act(a) for a in rows]}


@router.get("/audit")
def audit(limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0), _: User = Depends(require_admin),
          db: Session = Depends(get_db)):
    total = db.scalar(select(func.count(AuditLog.id)))
    rows = db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(limit).offset(offset))
    emails = dict(db.execute(select(User.id, User.email)).all())
    return {"total": total, "items": [
        {"id": r.id, "user_id": r.user_id, "user_email": emails.get(r.user_id), "action": r.action,
         "resource": r.resource, "resource_id": r.resource_id, "ip": r.ip, "details": r.details,
         "created_at": iso(r.created_at)} for r in rows]}
