"""AI assistant (RAG chat) endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.serializers import iso
from app.core.database import get_db
from app.core.deps import get_current_user
from app.db.models import Conversation, Message, User
from app.engines.rag.assistant import answer
from app.schemas import ChatIn, FeedbackIn, RenameIn

router = APIRouter(prefix="/api/chat", tags=["assistant"])


def _msg(m: Message) -> dict:
    return {"id": m.id, "role": m.role, "content": m.content, "sources": m.sources or [], "mode": m.mode,
            "feedback": m.feedback, "feedback_comment": m.feedback_comment, "created_at": iso(m.created_at)}


def _conv(c: Conversation, db: Session) -> dict:
    n = db.scalar(select(func.count(Message.id)).where(Message.conversation_id == c.id))
    return {"id": c.id, "title": c.title, "created_at": iso(c.created_at), "updated_at": iso(c.updated_at),
            "message_count": n}


def _own(db: Session, conv_id: int, user: User) -> Conversation:
    c = db.get(Conversation, conv_id)
    if c is None or c.user_id != user.id:
        raise HTTPException(404, "Conversation not found")
    return c


@router.get("/conversations")
def conversations(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Conversation).where(Conversation.user_id == user.id)
                      .order_by(Conversation.updated_at.desc()).limit(200))
    return [_conv(c, db) for c in rows]


@router.post("/conversations", status_code=201)
def new_conversation(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = Conversation(user_id=user.id)
    db.add(c)
    db.commit()
    return _conv(c, db)


@router.get("/conversations/{conv_id}")
def get_conversation(conv_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = _own(db, conv_id, user)
    return {**_conv(c, db), "messages": [_msg(m) for m in c.messages]}


@router.patch("/conversations/{conv_id}")
def rename_conversation(conv_id: int, body: RenameIn, user: User = Depends(get_current_user),
                        db: Session = Depends(get_db)):
    c = _own(db, conv_id, user)
    c.title = body.title.strip()
    db.commit()
    return _conv(c, db)


@router.delete("/conversations/{conv_id}", status_code=204)
def delete_conversation(conv_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = _own(db, conv_id, user)
    db.delete(c)
    db.commit()


@router.post("/message")
def send_message(body: ChatIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if body.conversation_id:
        conv = _own(db, body.conversation_id, user)
    else:
        conv = Conversation(user_id=user.id)
        db.add(conv)
        db.commit()
        db.refresh(conv)
    msg = answer(db, conv, body.message.strip(), category=body.category)
    return {"conversation": _conv(conv, db), "message": _msg(msg)}


@router.post("/messages/{message_id}/feedback")
def feedback(message_id: int, body: FeedbackIn, user: User = Depends(get_current_user),
             db: Session = Depends(get_db)):
    m = db.get(Message, message_id)
    if m is None or m.role != "assistant" or m.conversation.user_id != user.id:
        raise HTTPException(404, "Message not found")
    m.feedback = body.rating
    m.feedback_comment = body.comment
    db.commit()
    return _msg(m)
