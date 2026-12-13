"""Password hashing (bcrypt) and JWT token handling."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from app.core.config import get_settings

ROLES = ("admin", "analyst", "viewer")
ROLE_RANK = {"viewer": 0, "analyst": 1, "admin": 2}


def hash_password(password: str) -> str:
    # bcrypt only uses the first 72 bytes; we validate length at the schema level.
    return bcrypt.hashpw(password.encode("utf-8")[:72], bcrypt.gensalt(rounds=12)).decode("utf-8")


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8")[:72], hashed.encode("utf-8"))
    except ValueError:
        return False


def account_stamp(created_at: datetime) -> int:
    """Millisecond fingerprint of an account's creation time; ties a token to that exact account,
    so a token can never be used for a different account that later reuses the same id."""
    dt = created_at if created_at.tzinfo else created_at.replace(tzinfo=timezone.utc)
    return int(dt.timestamp() * 1000)


def create_access_token(user_id: int, role: str, created_at: datetime | None = None) -> str:
    s = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        **({"acc": account_stamp(created_at)} if created_at else {}),
        "role": role,
        "iat": now,
        "exp": now + timedelta(minutes=s.access_token_expire_minutes),
        "type": "access",
    }
    return jwt.encode(payload, s.secret_key, algorithm=s.jwt_algorithm)


def decode_token(token: str) -> dict:
    s = get_settings()
    return jwt.decode(token, s.secret_key, algorithms=[s.jwt_algorithm])
