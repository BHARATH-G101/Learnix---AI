"""Database engine, session factory and the portable embedding column type."""
from __future__ import annotations

from collections.abc import Generator

import numpy as np
from sqlalchemy import LargeBinary, create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.types import TypeDecorator, UserDefinedType

from app.core.config import get_settings

settings = get_settings()

# SQLite: allow use from FastAPI's worker threads. PostgreSQL: no server-side prepared statements, so the
# app also works through connection poolers such as Supabase's (PgBouncer).
_connect_args = {"check_same_thread": False} if settings.is_sqlite else (
    {"prepare_threshold": None} if settings.database_url.startswith("postgresql+psycopg") else {})
engine = create_engine(settings.database_url, connect_args=_connect_args, pool_pre_ping=True)

if settings.is_sqlite:

    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_conn, _):  # pragma: no cover - trivial
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA journal_mode=WAL")
        cur.close()


SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class _PgVector(UserDefinedType):
    """pgvector `vector` type without fixed dimension (dimension depends on embedder)."""

    cache_ok = True

    def get_col_spec(self, **kw):
        return "vector"

    def bind_processor(self, dialect):
        def process(value):
            if value is None:
                return None
            return "[" + ",".join(f"{float(x):.7g}" for x in value) + "]"

        return process

    def result_processor(self, dialect, coltype):
        def process(value):
            if value is None:
                return None
            if isinstance(value, str):
                return np.array([float(x) for x in value.strip("[]").split(",") if x], dtype=np.float32)
            return np.asarray(value, dtype=np.float32)

        return process


class EmbeddingType(TypeDecorator):
    """Stores a float32 vector. pgvector `vector` on PostgreSQL, raw bytes elsewhere."""

    impl = LargeBinary
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(_PgVector())
        return dialect.type_descriptor(LargeBinary())

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        arr = np.asarray(value, dtype=np.float32)
        if dialect.name == "postgresql":
            return arr.tolist()
        return arr.tobytes()

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        if dialect.name == "postgresql":
            return np.asarray(value, dtype=np.float32)
        return np.frombuffer(value, dtype=np.float32)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Create extensions (PostgreSQL) and all tables."""
    from app.db import models  # noqa: F401  (register models)

    if engine.dialect.name == "postgresql":
        with engine.begin() as conn:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(bind=engine)
    _add_missing_columns()


def _add_missing_columns() -> None:
    """Tiny in-place migration for databases created before a column existed (create_all never alters tables)."""
    from sqlalchemy import inspect

    cols = {c["name"] for c in inspect(engine).get_columns("users")}
    with engine.begin() as conn:
        if "google_sub" not in cols:
            conn.execute(text("ALTER TABLE users ADD COLUMN google_sub VARCHAR(64)"))
        if "approval_pending" not in cols:
            conn.execute(text("ALTER TABLE users ADD COLUMN approval_pending BOOLEAN NOT NULL DEFAULT false"))
        if "sessions_valid_after" not in cols:
            conn.execute(text("ALTER TABLE users ADD COLUMN sessions_valid_after TIMESTAMP"))
        conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_google_sub ON users (google_sub)"))
    msg_cols = {c["name"]: c["type"] for c in inspect(engine).get_columns("messages")}
    # PostgreSQL enforces lengths (SQLite doesn't): widen the answer label for long model names.
    if engine.dialect.name == "postgresql" and (getattr(msg_cols["mode"], "length", None) or 200) < 200:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE messages ALTER COLUMN mode TYPE VARCHAR(200)"))
    if "attachments" not in msg_cols:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE messages ADD COLUMN attachments JSON"))
    att_cols = {c["name"] for c in inspect(engine).get_columns("chat_attachments")}
    with engine.begin() as conn:
        if "image_b64" not in att_cols:
            conn.execute(text("ALTER TABLE chat_attachments ADD COLUMN image_b64 TEXT"))
        if "mime" not in att_cols:
            conn.execute(text("ALTER TABLE chat_attachments ADD COLUMN mime VARCHAR(60)"))
    _make_paths_portable()


def _make_paths_portable() -> None:
    """Rewrite full file paths saved by older versions (or on another computer) as DATA_DIR-relative ones."""
    from app.core.paths import portable

    with engine.begin() as conn:
        for table, col in (("documents", "stored_path"), ("datasets", "stored_path"), ("ml_models", "artifact_path")):
            try:
                rows = conn.execute(text(f"SELECT id, {col} FROM {table} WHERE {col} IS NOT NULL")).all()
            except Exception:
                continue
            for rid, value in rows:
                new = portable(value)
                if new != value:
                    conn.execute(text(f"UPDATE {table} SET {col} = :v WHERE id = :i"), {"v": new, "i": rid})


def check_db() -> bool:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False
