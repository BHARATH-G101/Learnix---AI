"""RAG assistant orchestration: history -> retrieval -> generation -> persisted message."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.db.models import Conversation, Message
from app.engines.rag.llm import generate
from app.engines.rag.retriever import build_query, retrieve, source_payload


def answer(db: Session, conversation: Conversation, question: str, category: str | None = None) -> Message:
    history = [(m.role, m.content) for m in conversation.messages][-10:]
    query = build_query(question, history)
    hits = retrieve(db, query, category=category)
    sources = []
    for i, h in enumerate(hits, start=1):
        p = source_payload(h, i)
        p["full_text"] = h["entry"].content
        sources.append(p)

    db.add(Message(conversation_id=conversation.id, role="user", content=question))
    text, mode = generate(question, history, sources)
    for p in sources:
        p.pop("full_text", None)
    msg = Message(conversation_id=conversation.id, role="assistant", content=text, sources=sources, mode=mode)
    db.add(msg)
    if conversation.title == "New conversation":
        conversation.title = (question[:60] + "...") if len(question) > 60 else question
    conversation.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(msg)
    return msg
