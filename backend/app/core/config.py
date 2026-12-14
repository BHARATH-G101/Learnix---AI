"""Application configuration loaded from environment variables / .env file."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(BACKEND_DIR.parent / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Learnix AI"
    environment: str = "development"  # development | production | test

    # Security
    secret_key: str = Field(default="change-me-in-production-please-use-a-long-random-string")
    access_token_expire_minutes: int = 720
    jwt_algorithm: str = "HS256"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Rate limiting (requests per window, per client)
    rate_limit_auth_per_minute: int = 10
    rate_limit_api_per_minute: int = 240

    # Database. SQLite by default (zero setup). For PostgreSQL + pgvector:
    #   postgresql+psycopg://user:pass@host:5432/learnix
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'data' / 'learnix.db').as_posix()}"

    # Storage
    data_dir: Path = BACKEND_DIR / "data"
    max_upload_mb: int = 25

    # Embeddings: auto | sentence-transformers | hashing
    embedding_backend: str = "auto"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    hashing_dim: int = 1024

    # Chunking
    chunk_size_words: int = 180
    chunk_overlap_words: int = 40
    near_duplicate_threshold: float = 0.97

    # LLM: auto | anthropic | ollama | extractive
    llm_provider: str = "auto"
    anthropic_api_key: str | None = None
    anthropic_model: str = "claude-opus-5-5"
    # Order to try AI providers when LLM_PROVIDER=auto (only those with keys are used).
    llm_order: str = "anthropic,groq,gemini,ollama"
    # Several keys per provider are allowed: comma-separated in *_API_KEYS (used in turn, with failover).
    anthropic_api_keys: str | None = None
    # Groq (fast hosted open models, OpenAI-compatible API): https://console.groq.com/keys
    groq_api_keys: str | None = None
    groq_api_key: str | None = None
    groq_model: str = "llama-3.3-70b-versatile"
    # Used instead of GROQ_MODEL when the user attaches images (must accept image input).
    groq_vision_model: str = "meta-llama/llama-4-scout-17b-16e-instruct"
    groq_base_url: str = "https://api.groq.com/openai/v1"
    # Google Gemini: https://aistudio.google.com/apikey
    gemini_api_keys: str | None = None
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-2.5-flash"
    gemini_image_model: str = "gemini-2.5-flash-image"  # for "create an image" requests
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta"
    ollama_base_url: str = "http://localhost:11434"

    # Cloudflare R2 for uploaded files, datasets and trained models (optional; local disk when unset).
    # Create an R2 bucket and an API token with Object Read & Write on it in the Cloudflare dashboard.
    r2_account_id: str | None = None
    r2_access_key_id: str | None = None
    r2_secret_access_key: str | None = None
    r2_bucket: str | None = None
    r2_endpoint: str | None = None  # only for a custom endpoint, e.g. EU jurisdiction buckets
    ollama_model: str = "llama3.1"
    rag_top_k: int = 5

    # Google Sign-In (optional). OAuth "Web application" client ID from Google Cloud Console.
    # Not a secret: it is sent to the browser so it can show the Google button.
    google_client_id: str | None = None
    rag_min_score: float = 0.15

    # Frontend build directory to serve in production (optional)
    frontend_dist: Path = BACKEND_DIR.parent / "frontend" / "dist"

    @field_validator("database_url")
    @classmethod
    def _driver(cls, v: str) -> str:
        """Accept connection strings as Supabase/Render/Heroku give them (postgres:// or postgresql://).
        Empty (e.g. a blank DATABASE_URL on a hosting dashboard) means the built-in SQLite database."""
        v = (v or "").strip()
        if not v:
            return cls.model_fields["database_url"].default
        for prefix in ("postgres://", "postgresql://"):
            if v.startswith(prefix):
                return "postgresql+psycopg://" + v[len(prefix):]
        return v

    @property
    def r2_configured(self) -> bool:
        return all((v or "").strip() for v in (self.r2_account_id or self.r2_endpoint, self.r2_access_key_id,
                                                self.r2_secret_access_key, self.r2_bucket))

    @property
    def upload_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def model_dir(self) -> Path:
        return self.data_dir / "models"

    @property
    def dataset_dir(self) -> Path:
        return self.data_dir / "datasets"

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    for d in (s.data_dir, s.upload_dir, s.model_dir, s.dataset_dir):
        d.mkdir(parents=True, exist_ok=True)
    return s
