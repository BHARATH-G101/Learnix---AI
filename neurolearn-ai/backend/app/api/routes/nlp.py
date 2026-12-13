"""NLP analysis endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.serializers import iso
from app.core.database import get_db
from app.core.deps import get_current_user
from app.db.models import NLPAnalysis, User
from app.engines import nlp
from app.schemas import NLPIn, SimilarityIn
from app.services.logs import record_activity

router = APIRouter(prefix="/api/nlp", tags=["nlp"])


@router.post("/analyze")
def analyze(body: NLPIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    result = nlp.analyze(body.text, set(body.tasks) if body.tasks else None)
    if body.save:
        rec = NLPAnalysis(user_id=user.id, input_preview=body.text[:1000], result={
            k: v for k, v in result.items() if k != "preprocessing"})
        db.add(rec)
        db.commit()
        result["analysis_id"] = rec.id
        record_activity(db, "nlp_analysis",
                        f"Analysed {result['stats']['words']} words of text "
                        f"({len(result.get('entities', {}).get('items', []))} entities, "
                        f"{len(result.get('keywords', []))} keywords)",
                        user_id=user.id, details={"analysis_id": rec.id})
    return result


@router.post("/similarity")
def similarity(body: SimilarityIn, _: User = Depends(get_current_user)):
    return nlp.similarity(body.text_a, body.text_b)


@router.get("/history")
def history(limit: int = Query(20, ge=1, le=100), user: User = Depends(get_current_user),
            db: Session = Depends(get_db)):
    rows = db.scalars(select(NLPAnalysis).where(NLPAnalysis.user_id == user.id)
                      .order_by(NLPAnalysis.created_at.desc()).limit(limit))
    return [{"id": r.id, "preview": r.input_preview[:200], "created_at": iso(r.created_at),
             "stats": r.result.get("stats"), "top_label": (r.result.get("classification", {}).get("labels") or [{}])[0].get("label"),
             "sentiment": r.result.get("sentiment", {}).get("label")} for r in rows]


@router.get("/history/{analysis_id}")
def history_item(analysis_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = db.get(NLPAnalysis, analysis_id)
    if r is None or r.user_id != user.id:
        raise HTTPException(404, "Analysis not found")
    return {"id": r.id, "input_preview": r.input_preview, "result": r.result, "created_at": iso(r.created_at)}
