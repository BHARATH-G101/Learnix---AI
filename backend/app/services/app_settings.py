"""Settings that admins change inside the app (stored in the app_settings table)."""
from __future__ import annotations

from typing import Literal

from sqlalchemy.orm import Session

from app.db.models import AppSetting

RegistrationMode = Literal["open", "approval", "closed"]
REGISTRATION_MODES: tuple[str, ...] = ("open", "approval", "closed")


def get_registration_mode(db: Session) -> str:
    row = db.get(AppSetting, "registration")
    mode = (row.value or {}).get("mode") if row else None
    return mode if mode in REGISTRATION_MODES else "open"


def set_registration_mode(db: Session, mode: str) -> None:
    row = db.get(AppSetting, "registration")
    if row is None:
        db.add(AppSetting(key="registration", value={"mode": mode}))
    else:
        row.value = {"mode": mode}
    db.commit()
