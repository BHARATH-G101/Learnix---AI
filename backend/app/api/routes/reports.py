"""Downloadable PDF / CSV reports built from live application data."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.db.models import ActivityLog, Document, KnowledgeEntry, MLModel, NLPAnalysis, PredictionRun, User
from app.engines.reports import build_csv, build_pdf, metric_rows
from app.engines.ml.trainer import ALGORITHM_LABELS
from app.services.logs import record_audit

router = APIRouter(prefix="/api/reports", tags=["reports"])
Fmt = Literal["pdf", "csv"]


def _send(content: bytes, fmt: str, name: str) -> Response:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M")
    media = "application/pdf" if fmt == "pdf" else "text/csv; charset=utf-8"
    return Response(content, media_type=media,
                    headers={"Content-Disposition": f'attachment; filename="learnix-{name}-{stamp}.{fmt}"'})


def _d(dt) -> str:
    return dt.strftime("%Y-%m-%d %H:%M") if dt else ""


@router.get("/knowledge")
def knowledge_report(request: Request, format: Fmt = "pdf", user: User = Depends(get_current_user),
                     db: Session = Depends(get_db)):
    docs = list(db.scalars(select(Document).order_by(Document.created_at.desc())))
    header = ["ID", "Title", "Type", "Status", "Category", "Words", "Entries", "Duplicate chunks", "Acquired"]
    rows = [[d.id, d.title, d.source_type, d.status, d.category, d.word_count, d.chunk_count, d.duplicate_chunks,
             _d(d.created_at)] for d in docs]
    record_audit(db, "report.knowledge", user_id=user.id, request=request, details={"format": format})
    if format == "csv":
        return _send(build_csv(header, rows), "csv", "knowledge")
    total_entries = db.scalar(select(func.count(KnowledgeEntry.id))) or 0
    cats = db.execute(select(KnowledgeEntry.category, func.count()).group_by(KnowledgeEntry.category)
                      .order_by(func.count().desc())).all()
    status = db.execute(select(Document.status, func.count()).group_by(Document.status)).all()
    pdf = build_pdf("Knowledge Acquisition Report", f"Prepared for {user.full_name}", [
        {"heading": "Overview", "paragraphs": [
            f"The knowledge base holds {total_entries} knowledge entries extracted from {len(docs)} sources.",
            "Status breakdown: " + ", ".join(f"{s}: {n}" for s, n in status) if status else "No documents yet."]},
        {"heading": "Knowledge by category", "table": {"header": ["Category", "Entries"],
                                                       "rows": [[c or "General", n] for c, n in cats]}},
        {"heading": "Sources", "table": {"header": header, "rows": rows,
                                         "widths": [22, 120, 34, 50, 70, 34, 34, 40, 66]}},
    ])
    return _send(pdf, "pdf", "knowledge")


@router.get("/nlp")
def nlp_report(request: Request, format: Fmt = "pdf", user: User = Depends(get_current_user),
               db: Session = Depends(get_db)):
    rows_db = list(db.scalars(select(NLPAnalysis).where(NLPAnalysis.user_id == user.id)
                              .order_by(NLPAnalysis.created_at.desc()).limit(200)))
    header = ["ID", "Date", "Words", "Sentences", "Topic", "Sentiment", "Entities", "Top keywords", "Text preview"]
    rows = []
    for r in rows_db:
        res = r.result or {}
        labels = (res.get("classification") or {}).get("labels") or [{}]
        rows.append([r.id, _d(r.created_at), (res.get("stats") or {}).get("words"),
                     (res.get("stats") or {}).get("sentences"), labels[0].get("label"),
                     (res.get("sentiment") or {}).get("label"), len((res.get("entities") or {}).get("items", [])),
                     ", ".join(k["keyword"] for k in (res.get("keywords") or [])[:5]), r.input_preview[:120]])
    record_audit(db, "report.nlp", user_id=user.id, request=request, details={"format": format})
    if format == "csv":
        return _send(build_csv(header, rows), "csv", "nlp")
    pdf = build_pdf("NLP Analysis Report", f"{len(rows)} saved analyses by {user.full_name}", [
        {"heading": "Analyses", "table": {"header": header[:-1], "rows": [r[:-1] for r in rows],
                                          "widths": [24, 66, 34, 44, 90, 46, 40, 160]}},
    ])
    return _send(pdf, "pdf", "nlp")


def _model_section(m: MLModel) -> list[dict]:
    mt = m.metrics or {}
    keys = {"classification": ["accuracy", "precision", "recall", "f1", "f1_macro", "roc_auc", "baseline_accuracy",
                               "train_rows", "test_rows", "training_seconds"],
            "regression": ["r2", "mae", "rmse", "mape", "baseline_rmse", "train_rows", "test_rows", "training_seconds"],
            "clustering": ["n_clusters", "silhouette", "davies_bouldin", "calinski_harabasz", "training_seconds"],
            "anomaly": ["anomalies", "anomaly_rate", "training_seconds"],
            "forecast": ["frequency", "periods", "test_periods", "mae", "rmse", "mape", "baseline_mae",
                         "training_seconds"]}.get(m.task, [])
    secs = [{"heading": f"{m.name} (#{m.id})", "paragraphs": [
        f"Task: {m.task} | Algorithm: {ALGORITHM_LABELS.get(m.algorithm, m.algorithm)} | Target: {m.target or '-'} "
        f"| Status: {m.status} | Trained: {_d(m.created_at)}",
        f"Evaluation: {mt.get('evaluation', '-')}. Features: {', '.join(m.features or []) or '-'}"
        + (f"\nError: {m.error}" if m.error else "")],
        "table": {"header": ["Metric", "Value"], "rows": metric_rows(mt, keys)}}]
    if mt.get("cv"):
        cv = mt["cv"]
        secs[0]["paragraphs"].append(f"{cv['folds']}-fold cross-validation ({cv['metric']}): "
                                     f"{cv['mean']} ± {cv['std']}")
    if mt.get("feature_importance"):
        secs.append({"heading": "Feature importance (permutation, held-out data)", "table": {
            "header": ["Feature", "Importance", "Std"],
            "rows": [[f["feature"], f["importance"], f["std"]] for f in mt["feature_importance"][:12]]}})
    if mt.get("confusion_matrix"):
        labels = mt["labels"]
        secs.append({"heading": "Confusion matrix (rows = actual, columns = predicted)", "table": {
            "header": ["Actual \\ Predicted", *labels],
            "rows": [[labels[i], *row] for i, row in enumerate(mt["confusion_matrix"])]}})
    return secs


@router.get("/models")
def models_report(request: Request, format: Fmt = "pdf", model_id: int | None = None,
                  user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    stmt = select(MLModel).order_by(MLModel.created_at.desc())
    if model_id:
        stmt = stmt.where(MLModel.id == model_id)
    models = list(db.scalars(stmt))
    if model_id and not models:
        raise HTTPException(404, "Model not found")
    header = ["ID", "Name", "Task", "Algorithm", "Target", "Status", "Accuracy", "F1", "R2", "RMSE", "MAE",
              "Silhouette", "Anomaly rate", "Trained"]
    rows = [[m.id, m.name, m.task, m.algorithm, m.target, m.status, *(
        (m.metrics or {}).get(k) for k in ("accuracy", "f1", "r2", "rmse", "mae", "silhouette", "anomaly_rate")),
        _d(m.created_at)] for m in models]
    record_audit(db, "report.models", user_id=user.id, request=request, details={"format": format, "model_id": model_id})
    if format == "csv":
        return _send(build_csv(header, rows), "csv", "model-evaluation")
    sections = [{"heading": "Summary", "paragraphs": [
        "All metrics are computed on held-out data not used for fitting (see each model's evaluation note). "
        "Baselines are shown so model value can be judged honestly."],
        "table": {"header": ["ID", "Name", "Task", "Status", "Accuracy", "F1", "R²", "RMSE"],
                  "rows": [[r[0], r[1], r[2], r[5], r[6], r[7], r[8], r[9]] for r in rows]}}]
    for i, m in enumerate(models[:30]):
        s = _model_section(m)
        s[0]["page_break"] = i == 0 and len(models) > 1
        sections += s
    pdf = build_pdf("Machine Learning Model Evaluation Report", f"{len(models)} model(s)", sections)
    return _send(pdf, "pdf", "model-evaluation")


@router.get("/predictions/{run_id}")
def prediction_report(run_id: int, request: Request, format: Fmt = "pdf", user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)):
    run = db.get(PredictionRun, run_id)
    if run is None:
        raise HTTPException(404, "Prediction run not found")
    m = db.get(MLModel, run.model_id)
    results = run.results or []
    if m and m.task == "forecast":
        header = ["Date", "Forecast", "Lower (95%)", "Upper (95%)"]
        rows = [[r["date"], r["forecast"], r["lower"], r["upper"]] for r in results]
    else:
        feat = list((results[0].get("input") or {}).keys()) if results else []
        extra = [k for k in ("confidence", "lower", "upper", "anomaly_score", "distance_to_centroid")
                 if results and k in results[0]]
        header = ["Row", *feat, "Prediction", *extra]
        rows = [[r["row"], *[(r.get("input") or {}).get(f) for f in feat], r["prediction"], *[r.get(k) for k in extra]]
                for r in results]
    record_audit(db, "report.prediction", user_id=user.id, request=request, resource="prediction_run",
                 resource_id=run_id, details={"format": format})
    if format == "csv":
        return _send(build_csv(header, rows), "csv", f"predictions-{run_id}")
    summary = run.summary or {}
    sections = [{"heading": "Prediction run", "paragraphs": [
        f"Model: {m.name if m else run.model_id} ({m.task if m else '-'}) | Rows: {run.input_rows} | "
        f"Created: {_d(run.created_at)}",
        f"Uncertainty: {summary.get('uncertainty_method') or 'not available for this model type'}"],
        "table": {"header": ["Summary", "Value"],
                  "rows": [[k, str(v)] for k, v in summary.items() if k != "uncertainty_method"]}}]
    if m:
        sections += _model_section(m)[:1]
    show = rows[:300]
    sections.append({"heading": f"Results (first {len(show)} of {len(rows)})",
                     "table": {"header": header[:8], "rows": [r[:8] for r in show]}})
    pdf = build_pdf("Prediction Report", f"Run #{run.id}", sections)
    return _send(pdf, "pdf", f"predictions-{run_id}")


@router.get("/activity")
def activity_report(request: Request, format: Fmt = "pdf", limit: int = Query(500, ge=1, le=5000),
                    user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    acts = list(db.scalars(select(ActivityLog).order_by(ActivityLog.created_at.desc()).limit(limit)))
    header = ["ID", "Time", "Type", "Level", "Message"]
    rows = [[a.id, _d(a.created_at), a.type, a.level, a.message] for a in acts]
    record_audit(db, "report.activity", user_id=user.id, request=request, details={"format": format})
    if format == "csv":
        return _send(build_csv(header, rows), "csv", "learning-activity")
    pdf = build_pdf("Learning Activity Report", f"Latest {len(rows)} activities", [
        {"heading": "Activity log", "paragraphs": [
            "Learnix AI learns by acquiring and indexing new knowledge (immediately searchable) and by "
            "explicitly training or retraining ML models. Conversations do not change model weights."],
         "table": {"header": header, "rows": rows, "widths": [26, 70, 80, 36, 300]}}])
    return _send(pdf, "pdf", "learning-activity")
