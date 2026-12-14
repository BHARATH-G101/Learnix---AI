"""RAG assistant orchestration: history -> attached files + retrieval -> generation -> persisted message."""
from __future__ import annotations

import re
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import ChatAttachment, Conversation, Message
from app.engines.rag.llm import generate
from app.engines.rag.retriever import build_query, keyword_overlap, retrieve, source_payload

ATTACH_BUDGET = 14000      # characters of attached-file text sent with one question (~3.5k tokens)
MAX_FILES_IN_CONTEXT = 5   # files attached now + recent ones from earlier in the same conversation


def _chunks(text: str, size: int = 1000) -> list[str]:
    """Split text into ~size-char pieces on paragraph/sentence boundaries."""
    parts = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    out: list[str] = []
    buf = ""
    for p in parts:
        while len(p) > size:  # very long paragraph: cut at a sentence end near the limit
            cut = max(p.rfind(". ", 0, size), p.rfind("\n", 0, size))
            cut = cut + 1 if cut > size // 2 else size
            out.append(p[:cut].strip())
            p = p[cut:].strip()
        if len(buf) + len(p) + 2 <= size:
            buf = f"{buf}\n\n{p}" if buf else p
        else:
            if buf:
                out.append(buf)
            buf = p
    if buf:
        out.append(buf)
    return out


def excerpt_for(text: str, question: str, budget: int) -> str:
    """The whole file if it fits; otherwise its opening plus the parts most relevant to the question, in order."""
    if len(text) <= budget:
        return text
    chunks = _chunks(text)
    keep = {0}
    used = len(chunks[0])
    ranked = sorted(range(1, len(chunks)), key=lambda i: keyword_overlap(question, chunks[i]), reverse=True)
    for i in ranked:
        if used + len(chunks[i]) > budget:
            continue
        keep.add(i)
        used += len(chunks[i])
    pieces, last = [], -1
    for i in sorted(keep):
        if last != -1 and i != last + 1:
            pieces.append("[...]")
        pieces.append(chunks[i])
        last = i
    return "\n\n".join(pieces)


def attachment_meta(a: ChatAttachment) -> dict:
    return {"id": a.id, "filename": a.filename, "kind": a.kind, "size_bytes": a.size_bytes, "chars": len(a.text),
            "image": bool(a.image_b64)}


def _files_for(db: Session, conversation: Conversation, user_id: int, new_ids: list[int]) -> list[ChatAttachment]:
    """Files attached now, plus the most recent ones from earlier messages so follow-up questions still see them."""
    earlier: list[int] = []
    for m in conversation.messages:
        for a in (m.attachments or []):
            if a.get("id") not in earlier:
                earlier.append(a.get("id"))
    ids = list(dict.fromkeys(new_ids + [i for i in reversed(earlier) if i not in new_ids]))[:MAX_FILES_IN_CONTEXT]
    if not ids:
        return []
    rows = {a.id: a for a in db.scalars(select(ChatAttachment).where(ChatAttachment.id.in_(ids),
                                                                     ChatAttachment.user_id == user_id))}
    return [rows[i] for i in ids if i in rows]


def answer(db: Session, conversation: Conversation, question: str, category: str | None = None,
           attachment_ids: list[int] | None = None, style: str = "auto") -> Message:
    history = [(m.role, m.content) for m in conversation.messages][-10:]
    files = _files_for(db, conversation, conversation.user_id, list(attachment_ids or []))
    new_files = [f for f in files if f.id in set(attachment_ids or [])]

    sources: list[dict] = []
    # Attached files first: they are what the user is asking about.
    images = [{"name": f.filename, "mime": f.mime or "image/jpeg", "b64": f.image_b64} for f in files if f.image_b64][:4]
    text_files = [f for f in files if f.text]
    per_file = ATTACH_BUDGET // max(1, len(text_files))
    for f in text_files:
        text = excerpt_for(f.text, question, per_file)
        sources.append({
            "rank": len(sources) + 1, "entry_id": None, "document_id": None, "attachment_id": f.id, "attachment": True,
            "title": f.filename, "category": "Attached file", "score": 1.0, "vector_score": 1.0, "keyword_score": 1.0,
            "excerpt": f.text[:400] + ("..." if len(f.text) > 400 else ""), "full_text": text,
        })
    query = build_query(question, history)
    for h in retrieve(db, query, category=category):
        p = source_payload(h, len(sources) + 1)
        p["full_text"] = h["entry"].content
        sources.append(p)

    db.add(Message(conversation_id=conversation.id, role="user", content=question,
                   attachments=[attachment_meta(f) for f in new_files] or None))
    text, mode = generate(question, history, sources, images=images, style=style)
    for p in sources:
        p.pop("full_text", None)
    msg = Message(conversation_id=conversation.id, role="assistant", content=text, sources=sources, mode=mode)
    db.add(msg)
    if conversation.title == "New conversation":
        title = question if question.strip() else (new_files[0].filename if new_files else "New conversation")
        conversation.title = (title[:60] + "...") if len(title) > 60 else title
    conversation.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(msg)
    return msg


def make_image(db: Session, conversation: Conversation, prompt: str) -> Message:
    """An image-generation turn: the user's prompt, then an assistant message carrying the picture (or why not)."""
    import base64

    from app.engines.rag.imagegen import ImageGenError, generate_image

    db.add(Message(conversation_id=conversation.id, role="user", content=prompt))
    try:
        img, mime, caption, model = generate_image(prompt)
        ext = {"image/jpeg": "jpg", "image/webp": "webp"}.get(mime, "png")
        a = ChatAttachment(user_id=conversation.user_id, filename=f"learnix-image.{ext}", kind="generated", size_bytes=len(img),
                           text="", image_b64=base64.b64encode(img).decode(), mime=mime)
        db.add(a)
        db.flush()
        msg = Message(conversation_id=conversation.id, role="assistant", content=caption or "Here is your image.",
                      sources=[], mode=f"gemini-image:{model}", attachments=[attachment_meta(a)])
    except ImageGenError as exc:
        msg = Message(conversation_id=conversation.id, role="assistant", content=str(exc), sources=[], mode="image (unavailable)")
    db.add(msg)
    if conversation.title == "New conversation":
        conversation.title = (prompt[:60] + "...") if len(prompt) > 60 else prompt
    conversation.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(msg)
    return msg
