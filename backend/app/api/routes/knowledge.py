"""Knowledge acquisition (documents) and knowledge base (entries) endpoints."""
from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, Request, UploadFile
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.api.serializers import document_out, entry_out
from app.core.config import get_settings
from app.core.storage import delete_file, save_file
from app.core.database import get_db
from app.core.deps import get_current_user, require_admin, require_analyst
from app.db.models import Document, KnowledgeEntry, User
from app.engines import vector_store
from app.engines.acquisition.extractors import ExtractionError, detect_type, validate_content
from app.engines.acquisition.pipeline import process_document, reembed_entry, reindex_all
from app.engines.nlp.classify import CATEGORIES
from app.engines.rag.retriever import retrieve, source_payload
from app.schemas import EntryUpdate, ManualKnowledgeIn, SemanticSearchIn
from app.services.logs import record_activity, record_audit

router = APIRouter(prefix="/api", tags=["knowledge"])

_SAFE = re.compile(r"[^A-Za-z0-9._ -]+")


def _safe_name(name: str) -> str:
    base = Path(name or "upload").name
    return (_SAFE.sub("_", base).strip() or "upload")[:200]


_ACRONYMS = {"ai", "it", "ml", "nlp", "hr", "api", "faq", "ui", "ux", "sql", "kpi", "crm", "erp", "iot", "gdpr"}


def _title(name: str) -> str:
    t = re.sub(r"[_\-]+", " ", Path(name).stem).strip() or "Untitled"
    words = [w.upper() if w.lower() in _ACRONYMS else w for w in t.split()]
    t = " ".join(words)
    return (t[0].upper() + t[1:])[:300]


# ---------------------------------------------------------------- acquisition
@router.post("/acquisition/upload", status_code=202)
async def upload_documents(background: BackgroundTasks, request: Request, files: list[UploadFile] = File(...),
                           user: User = Depends(require_analyst), db: Session = Depends(get_db)):
    s = get_settings()
    if not files:
        raise HTTPException(400, "No files were provided")
    if len(files) > 20:
        raise HTTPException(400, "Upload at most 20 files at a time")
    accepted, rejected = [], []
    for f in files:
        name = _safe_name(f.filename)
        try:
            kind = detect_type(name)
            data = await f.read(s.max_upload_mb * 1024 * 1024 + 1)
            if len(data) > s.max_upload_mb * 1024 * 1024:
                raise ExtractionError(f"File exceeds the {s.max_upload_mb} MB limit")
            validate_content(kind, data)
        except ExtractionError as exc:
            rejected.append({"filename": name, "error": str(exc)})
            record_activity(db, "error", f"Rejected upload '{name}': {exc}", level="warning", user_id=user.id)
            continue
        try:
            key = save_file(f"uploads/{uuid.uuid4().hex}{Path(name).suffix.lower()}", data, f.content_type)
        except Exception as exc:  # e.g. R2 unreachable or wrong credentials
            rejected.append({"filename": name, "error": f"Could not store the file: {type(exc).__name__}"})
            record_activity(db, "error", f"Could not store upload '{name}': {exc}", level="error", user_id=user.id)
            continue
        doc = Document(title=_title(name), source_type=kind, filename=name, stored_path=key,
                       size_bytes=len(data), status="pending", uploaded_by=user.id)
        db.add(doc)
        db.commit()
        db.refresh(doc)
        background.add_task(process_document, doc.id)
        accepted.append(document_out(doc))
        record_audit(db, "document.upload", user_id=user.id, request=request, resource="document",
                     resource_id=doc.id, details={"filename": name, "bytes": len(data)})
    if not accepted and rejected:
        raise HTTPException(400, {"message": "No files were accepted", "rejected": rejected})
    return {"accepted": accepted, "rejected": rejected}


@router.post("/acquisition/text", status_code=202)
def add_manual_knowledge(body: ManualKnowledgeIn, background: BackgroundTasks, request: Request,
                         user: User = Depends(require_analyst), db: Session = Depends(get_db)):
    data = body.content.encode("utf-8")
    key = save_file(f"uploads/{uuid.uuid4().hex}.txt", data, "text/plain; charset=utf-8")
    doc = Document(title=body.title.strip(), source_type="manual", filename=None, stored_path=key,
                   size_bytes=len(data), status="pending", uploaded_by=user.id)
    db.add(doc)
    db.commit()
    db.refresh(doc)
    background.add_task(process_document, doc.id)
    record_audit(db, "document.manual_text", user_id=user.id, request=request, resource="document",
                 resource_id=doc.id)
    return document_out(doc)


@router.get("/documents")
def list_documents(status: str | None = None, source_type: str | None = None, q: str | None = None,
                   limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0),
                   _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    stmt = select(Document)
    if status:
        stmt = stmt.where(Document.status == status)
    if source_type:
        stmt = stmt.where(Document.source_type == source_type)
    if q:
        stmt = stmt.where(Document.title.ilike(f"%{q}%"))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    docs = db.scalars(stmt.order_by(Document.created_at.desc(), Document.id.desc()).limit(limit).offset(offset))
    return {"total": total, "items": [document_out(d) for d in docs]}


@router.get("/documents/{doc_id}")
def get_document(doc_id: int, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    doc = db.get(Document, doc_id)
    if doc is None:
        raise HTTPException(404, "Document not found")
    out = document_out(doc)
    out["entries"] = [entry_out(e, full=False) for e in sorted(doc.entries, key=lambda e: e.chunk_index)]
    return out


@router.post("/documents/{doc_id}/reprocess", status_code=202)
def reprocess_document(doc_id: int, background: BackgroundTasks, request: Request,
                       user: User = Depends(require_analyst), db: Session = Depends(get_db)):
    doc = db.get(Document, doc_id)
    if doc is None:
        raise HTTPException(404, "Document not found")
    if doc.status in ("extracting", "analyzing", "embedding"):
        raise HTTPException(409, "Document is currently being processed")
    for e in list(doc.entries):
        db.delete(e)
    doc.status, doc.error, doc.chunk_count, doc.duplicate_chunks = "pending", None, 0, 0
    db.commit()
    vector_store.invalidate()
    background.add_task(process_document, doc.id)
    record_audit(db, "document.reprocess", user_id=user.id, request=request, resource="document", resource_id=doc.id)
    return document_out(doc)


@router.delete("/documents/{doc_id}", status_code=204)
def delete_document(doc_id: int, request: Request, user: User = Depends(require_analyst),
                    db: Session = Depends(get_db)):
    doc = db.get(Document, doc_id)
    if doc is None:
        raise HTTPException(404, "Document not found")
    if user.role != "admin" and doc.uploaded_by != user.id:
        raise HTTPException(403, "Only the uploader or an admin can delete this document")
    title, n = doc.title, len(doc.entries)
    if doc.stored_path:
        delete_file(doc.stored_path)
    db.delete(doc)
    db.commit()
    vector_store.invalidate()
    record_activity(db, "knowledge_updated", f"Deleted document '{title}' and its {n} knowledge entries",
                    user_id=user.id, details={"document_id": doc_id})
    record_audit(db, "document.delete", user_id=user.id, request=request, resource="document", resource_id=doc_id)


# ---------------------------------------------------------------- knowledge base
@router.get("/knowledge/categories")
def categories(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.execute(select(KnowledgeEntry.category, func.count()).group_by(KnowledgeEntry.category)).all()
    counts = {c or "General": n for c, n in rows}
    names = sorted(set(CATEGORIES) | {"General"} | set(counts))
    return [{"name": c, "count": counts.get(c, 0)} for c in names]


@router.get("/knowledge")
def list_entries(q: str | None = Query(None, max_length=200), category: str | None = None,
                 document_id: int | None = None, sort: str = "newest",
                 limit: int = Query(25, ge=1, le=200), offset: int = Query(0, ge=0),
                 _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    stmt = select(KnowledgeEntry)
    if q:
        terms = [t for t in q.split() if t][:8]
        for t in terms:
            like = f"%{t}%"
            stmt = stmt.where(or_(KnowledgeEntry.content.ilike(like), KnowledgeEntry.title.ilike(like)))
    if category:
        stmt = stmt.where(KnowledgeEntry.category == category)
    if document_id:
        stmt = stmt.where(KnowledgeEntry.document_id == document_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    order = {"newest": KnowledgeEntry.created_at.desc(), "oldest": KnowledgeEntry.created_at.asc(),
             "updated": KnowledgeEntry.updated_at.desc(), "title": KnowledgeEntry.title.asc()}.get(
        sort, KnowledgeEntry.created_at.desc())
    rows = db.scalars(stmt.options(selectinload(KnowledgeEntry.document)).order_by(order, KnowledgeEntry.id.desc())
                      .limit(limit).offset(offset))
    return {"total": total, "items": [entry_out(e, full=False) for e in rows]}


@router.post("/knowledge/search")
def semantic_search(body: SemanticSearchIn, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    hits = retrieve(db, body.query, top_k=body.top_k, category=body.category, min_score=0.0)
    return {"query": body.query, "results": [source_payload(h, i) for i, h in enumerate(hits, start=1)]}


@router.get("/knowledge/{entry_id}")
def get_entry(entry_id: int, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    e = db.get(KnowledgeEntry, entry_id)
    if e is None:
        raise HTTPException(404, "Knowledge entry not found")
    return entry_out(e)


@router.patch("/knowledge/{entry_id}")
def update_entry(entry_id: int, body: EntryUpdate, request: Request, user: User = Depends(require_analyst),
                 db: Session = Depends(get_db)):
    e = db.get(KnowledgeEntry, entry_id)
    if e is None:
        raise HTTPException(404, "Knowledge entry not found")
    changes = body.model_dump(exclude_none=True)
    if not changes:
        raise HTTPException(400, "Nothing to update")
    for k, v in changes.items():
        setattr(e, k, v.strip() if isinstance(v, str) else v)
    if "content" in changes:
        reembed_entry(e)
    e.version += 1
    e.updated_at = datetime.now(timezone.utc)
    e.updated_by = user.id
    db.commit()
    vector_store.invalidate()
    record_activity(db, "knowledge_updated", f"Updated knowledge entry #{e.id} '{e.title}' (v{e.version})",
                    user_id=user.id, details={"entry_id": e.id, "fields": sorted(changes)})
    record_audit(db, "knowledge.update", user_id=user.id, request=request, resource="knowledge_entry",
                 resource_id=e.id, details={"fields": sorted(changes)})
    return entry_out(e)


@router.delete("/knowledge/{entry_id}", status_code=204)
def delete_entry(entry_id: int, request: Request, user: User = Depends(require_analyst),
                 db: Session = Depends(get_db)):
    e = db.get(KnowledgeEntry, entry_id)
    if e is None:
        raise HTTPException(404, "Knowledge entry not found")
    doc = e.document
    title = e.title
    db.delete(e)
    if doc is not None:
        doc.chunk_count = max(0, (doc.chunk_count or 1) - 1)
    db.commit()
    vector_store.invalidate()
    record_activity(db, "knowledge_updated", f"Deleted knowledge entry '{title}'", user_id=user.id,
                    details={"entry_id": entry_id})
    record_audit(db, "knowledge.delete", user_id=user.id, request=request, resource="knowledge_entry",
                 resource_id=entry_id)


@router.post("/knowledge/reindex")
def reindex(request: Request, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    n = reindex_all(db)
    record_activity(db, "reindex", f"Re-indexed {n} knowledge entries with the current embedding model",
                    user_id=user.id)
    record_audit(db, "knowledge.reindex", user_id=user.id, request=request, details={"entries": n})
    return {"reindexed": n}
