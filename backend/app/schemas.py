"""Pydantic request/response schemas (input validation)."""
from __future__ import annotations

import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator


def check_strength(v: str) -> str:
    if not re.search(r"[A-Za-z]", v) or not re.search(r"\d", v):
        raise ValueError("Password must contain at least one letter and one number")
    return v


class RegisterIn(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=8, max_length=72)

    @field_validator("password")
    @classmethod
    def strong(cls, v: str) -> str:
        return check_strength(v)

    @field_validator("full_name")
    @classmethod
    def clean_name(cls, v: str) -> str:
        return v.strip()


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=72)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    full_name: str
    role: str
    is_active: bool
    created_at: datetime
    last_login: datetime | None = None
    google_linked: bool = False
    approval_pending: bool = False

    @model_validator(mode="before")
    @classmethod
    def _google(cls, v):
        if hasattr(v, "google_sub"):
            return {**{k: getattr(v, k) for k in ("id", "email", "full_name", "role", "is_active", "created_at", "last_login")},
                    "google_linked": bool(v.google_sub), "approval_pending": bool(getattr(v, "approval_pending", False))}
        return v


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class GoogleAuthIn(BaseModel):
    credential: str = Field(min_length=20, max_length=8192)


class ProfileUpdate(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)


class AdminCreateUser(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=8, max_length=72)
    role: Literal["admin", "analyst", "viewer"] = "analyst"

    @field_validator("password")
    @classmethod
    def strong(cls, v: str) -> str:
        return check_strength(v)


class AppSettingsIn(BaseModel):
    registration_mode: Literal["open", "approval", "closed"]


class UserAdminUpdate(BaseModel):
    """Admin-only changes to any account. Setting email or password needs no current password."""
    role: Literal["admin", "analyst", "viewer"] | None = None
    is_active: bool | None = None
    email: EmailStr | None = None
    password: str | None = Field(default=None, min_length=8, max_length=72)

    @field_validator("password")
    @classmethod
    def strong(cls, v: str | None) -> str | None:
        return None if v is None else check_strength(v)


class ManualKnowledgeIn(BaseModel):
    title: str = Field(min_length=2, max_length=300)
    content: str = Field(min_length=10, max_length=500_000)


class EntryUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=300)
    content: str | None = Field(default=None, min_length=3, max_length=50_000)
    category: str | None = Field(default=None, min_length=2, max_length=80)


class SemanticSearchIn(BaseModel):
    query: str = Field(min_length=2, max_length=2000)
    top_k: int = Field(default=8, ge=1, le=50)
    category: str | None = None


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=8000)
    conversation_id: int | None = None
    category: str | None = None
    attachment_ids: list[int] = Field(default_factory=list, max_length=5)
    mode: str = Field(default="auto", pattern="^(auto|fast|quality|image)$")


class FeedbackIn(BaseModel):
    rating: Literal[1, -1]
    comment: str | None = Field(default=None, max_length=2000)


class RenameIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class NLPIn(BaseModel):
    text: str = Field(min_length=3, max_length=200_000)
    tasks: list[Literal["preprocess", "entities", "keywords", "classification", "sentiment", "summary"]] | None = None
    save: bool = True


class SimilarityIn(BaseModel):
    text_a: str = Field(min_length=1, max_length=50_000)
    text_b: str = Field(min_length=1, max_length=50_000)


class TrainIn(BaseModel):
    dataset_id: int
    task: Literal["classification", "regression", "clustering", "anomaly"]
    algorithm: str = Field(min_length=2, max_length=60)
    target: str | None = None
    features: list[str] | None = None
    params: dict | None = None
    name: str | None = Field(default=None, max_length=200)


class CompareIn(BaseModel):
    dataset_id: int
    task: Literal["classification", "regression"]
    target: str
    algorithms: list[str] | None = None
    features: list[str] | None = None


class ForecastTrainIn(BaseModel):
    dataset_id: int
    date_column: str
    target: str
    horizon: int = Field(default=12, ge=1, le=365)
    aggregation: Literal["sum", "mean"] = "sum"
    name: str | None = Field(default=None, max_length=200)


class PredictIn(BaseModel):
    rows: list[dict] = Field(min_length=1, max_length=10_000)


class ForecastIn(BaseModel):
    horizon: int = Field(default=12, ge=1, le=365)
