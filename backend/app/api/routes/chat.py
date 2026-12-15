"""AI assistant (RAG chat) endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.serializers import iso
from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.config import get_settings
from app.db.models import ChatAttachment, Conversation, Message, User
from app.engines.acquisition.extractors import ExtractionError
from app.engines.rag.chatfiles import read_chat_file
from app.engines.rag.assistant import answer, attachment_meta, make_image
from app.engines.rag.imagegen import wants_image
from app.schemas import ChatIn, FeedbackIn, RenameIn

router = APIRouter(prefix="/api/chat", tags=["assistant"])


def _msg(m: Message) -> dict:
    return {"id": m.id, "role": m.role, "content": m.content, "sources": m.sources or [], "mode": m.mode,
            "feedback": m.feedback, "feedback_comment": m.feedback_comment, "attachments": m.attachments or [],
            "created_at": iso(m.created_at)}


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
    text = body.message.strip()
    if body.mode == "image" or (body.mode == "auto" and not body.attachment_ids and wants_image(text)):
        msg = make_image(db, conv, text)
    else:
        msg = answer(db, conv, text, category=body.category, attachment_ids=body.attachment_ids,
                     style=body.mode if body.mode in ("fast", "quality") else "auto")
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


MAX_ATTACH_CHARS = 400_000  # text kept per attached file


@router.post("/attachments", status_code=201)
async def upload_attachments(files: list[UploadFile] = File(...), user: User = Depends(get_current_user),
                             db: Session = Depends(get_db)):
    """Attach files to the next chat message (like ChatGPT/Claude). The text is read now and used to answer;
    the file is not added to the knowledge base."""
    s = get_settings()
    if not files:
        raise HTTPException(400, "No files were provided")
    if len(files) > 5:
        raise HTTPException(400, "Attach at most 5 files at a time")
    accepted, rejected = [], []
    for f in files:
        name = (f.filename or "file").replace("\\", "/").split("/")[-1][:200] or "file"
        try:
            data = await f.read(s.max_upload_mb * 1024 * 1024 + 1)
            if len(data) > s.max_upload_mb * 1024 * 1024:
                raise ExtractionError(f"File exceeds the {s.max_upload_mb} MB limit")
            cf = read_chat_file(name, data)
            text = cf.text.replace("\x00", "").strip()  # PostgreSQL text can't hold NUL characters
            if not text and not cf.image_b64:
                raise ExtractionError("No readable content was found in this file")
            a = ChatAttachment(user_id=user.id, filename=name, kind=cf.kind, size_bytes=len(data), text=text[:MAX_ATTACH_CHARS],
                               image_b64=cf.image_b64, mime=cf.mime)
            db.add(a)
            db.flush()
            accepted.append(attachment_meta(a))
        except ExtractionError as exc:
            rejected.append({"filename": name, "error": str(exc)})
        except Exception:  # unreadable/corrupt file
            rejected.append({"filename": name, "error": "This file could not be read"})
    db.commit()
    return {"accepted": accepted, "rejected": rejected}


@router.get("/attachments/{att_id}/image")
def attachment_image(att_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """The picture of an attached or generated image (owner only)."""
    import base64

    a = db.get(ChatAttachment, att_id)
    if a is None or a.user_id != user.id or not a.image_b64:
        raise HTTPException(404, "Image not found")
    return Response(base64.b64decode(a.image_b64), media_type=a.mime or "image/jpeg",
                    headers={"Cache-Control": "private, max-age=86400"})


@router.get("/messages/{message_id}/pdf")
def message_pdf(message_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Download an assistant answer (with its question and any generated image) as a PDF."""
    import re as _re

    from app.engines.rag.pdfexport import answer_pdf

    m = db.get(Message, message_id)
    if m is None or m.role != "assistant" or m.conversation.user_id != user.id:
        raise HTTPException(404, "Message not found")
    earlier = [x for x in m.conversation.messages if x.id < m.id and x.role == "user"]
    question = earlier[-1].content if earlier else None
    images = []
    for meta in m.attachments or []:
        a = db.get(ChatAttachment, meta.get("id"))
        if a is not None and a.user_id == user.id and a.image_b64:
            images.append((a.mime or "image/jpeg", a.image_b64))
    title = m.conversation.title or "Learnix AI answer"
    pdf = answer_pdf(title, question, m.content, images)
    name = _re.sub(r"[^A-Za-z0-9]+", "-", title).strip("-")[:60] or "learnix-answer"
    return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{name}.pdf"'})
