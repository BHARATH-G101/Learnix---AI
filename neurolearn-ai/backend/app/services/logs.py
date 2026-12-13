"""Learning-activity and audit logging helpers."""
from __future__ import annotations

import logging

from fastapi import Request
from sqlalchemy.orm import Session

from app.core.rate_limit import client_ip
from app.db.models import ActivityLog, AuditLog

log = logging.getLogger("learnix")

ACTIVITY_TYPES = (
    "knowledge_acquired",
    "document_processed",
    "nlp_analysis",
    "model_trained",
    "knowledge_updated",
    "prediction",
    "reindex",
    "error",
)


def record_activity(
    db: Session,
    type_: str,
    message: str,
    *,
    level: str = "info",
    details: dict | None = None,
    user_id: int | None = None,
    commit: bool = True,
) -> ActivityLog:
    entry = ActivityLog(type=type_, message=message, level=level, details=details, user_id=user_id)
    db.add(entry)
    if commit:
        db.commit()
    if level == "error":
        log.error("%s: %s", type_, message)
    return entry


def record_audit(
    db: Session,
    action: str,
    *,
    user_id: int | None,
    request: Request | None = None,
    resource: str | None = None,
    resource_id: str | int | None = None,
    details: dict | None = None,
    commit: bool = True,
) -> None:
    db.add(
        AuditLog(
            user_id=user_id,
            action=action,
            resource=resource,
            resource_id=str(resource_id) if resource_id is not None else None,
            ip=client_ip(request) if request is not None else None,
            details=details,
        )
    )
    if commit:
        db.commit()
