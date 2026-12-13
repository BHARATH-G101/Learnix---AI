"""File storage for uploads, datasets and trained models: Cloudflare R2 when configured, else the local disk.

Every file has a *key* such as "uploads/ab12.pdf", "datasets/cd34.csv" or "models/model_7.joblib" (this is what
the database stores). With R2 configured (R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY, R2_BUCKET)
files live in that bucket and survive server restarts and redeploys; otherwise they live under DATA_DIR.
Files written to the local disk before R2 was switched on are still found there and copied into R2 on first use.
"""
from __future__ import annotations

import logging
import threading
from functools import lru_cache
from pathlib import Path

from app.core.config import get_settings
from app.core.paths import portable, resolve_stored

log = logging.getLogger("learnix.storage")


class FileMissing(FileNotFoundError):
    pass


class LocalStorage:
    kind = "local"

    def __init__(self, root: Path):
        self.root = root

    @property
    def description(self) -> str:
        return f"local disk ({self.root})"

    def _path(self, key: str) -> Path:
        p = resolve_stored(key)
        if p is None:
            raise FileMissing(key)
        return p

    def put(self, key: str, data: bytes, content_type: str | None = None) -> None:
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)

    def get(self, key: str) -> bytes:
        p = self._path(key)
        if not p.exists():
            raise FileMissing(key)
        return p.read_bytes()

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)

    def exists(self, key: str) -> bool:
        return self._path(key).exists()


class R2Storage:
    """Cloudflare R2 through its S3-compatible API."""

    kind = "r2"

    def __init__(self, account_id: str, access_key: str, secret_key: str, bucket: str, endpoint: str | None = None):
        import boto3
        from botocore.config import Config

        self.bucket = bucket
        self.endpoint = endpoint or f"https://{account_id}.r2.cloudflarestorage.com"
        self.client = boto3.client(
            "s3", endpoint_url=self.endpoint, aws_access_key_id=access_key, aws_secret_access_key=secret_key,
            region_name="auto", config=Config(signature_version="s3v4", retries={"max_attempts": 3, "mode": "standard"},
                                              connect_timeout=10, read_timeout=60))

    @property
    def description(self) -> str:
        return f"Cloudflare R2 (bucket '{self.bucket}')"

    def put(self, key: str, data: bytes, content_type: str | None = None) -> None:
        extra = {"ContentType": content_type} if content_type else {}
        self.client.put_object(Bucket=self.bucket, Key=key, Body=data, **extra)

    def get(self, key: str) -> bytes:
        from botocore.exceptions import ClientError

        try:
            return self.client.get_object(Bucket=self.bucket, Key=key)["Body"].read()
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") in ("NoSuchKey", "404", "NotFound"):
                raise FileMissing(key) from exc
            raise

    def delete(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=key)

    def exists(self, key: str) -> bool:
        from botocore.exceptions import ClientError

        try:
            self.client.head_object(Bucket=self.bucket, Key=key)
            return True
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") in ("NoSuchKey", "404", "NotFound"):
                return False
            raise


@lru_cache
def get_storage() -> LocalStorage | R2Storage:
    s = get_settings()
    if s.r2_configured:
        return R2Storage(s.r2_account_id, s.r2_access_key_id, s.r2_secret_access_key, s.r2_bucket, s.r2_endpoint)
    return LocalStorage(s.data_dir)


def storage_status() -> dict:
    st = get_storage()
    return {"backend": st.kind, "description": st.description, "persistent": st.kind == "r2"}


def _key(stored: str) -> str:
    key = portable(stored) or stored
    return key.replace("\\", "/")


def save_file(key: str, data: bytes, content_type: str | None = None) -> str:
    """Store bytes under key ('uploads/x.pdf'); returns the key to save in the database."""
    get_storage().put(key, data, content_type)
    return key


def read_file(stored: str) -> bytes:
    """Read a stored file. With R2 on, a file still only on the local disk is read there and copied to R2."""
    key, st = _key(stored), get_storage()
    try:
        return st.get(key)
    except FileMissing:
        if st.kind == "r2":
            local = resolve_stored(stored)
            if local is not None and local.exists():
                data = local.read_bytes()
                try:
                    st.put(key, data)
                    log.info("Copied %s from the local disk into R2", key)
                except Exception as exc:  # reading still works even if the copy fails
                    log.warning("Could not copy %s to R2: %s", key, exc)
                return data
        raise


def delete_file(stored: str | None) -> None:
    if not stored:
        return
    key, st = _key(stored), get_storage()
    try:
        st.delete(key)
    except Exception as exc:
        log.warning("Could not delete %s from %s: %s", key, st.kind, exc)
    if st.kind == "r2":  # also remove any leftover local copy
        local = resolve_stored(stored)
        if local is not None:
            local.unlink(missing_ok=True)
    _artifact_cache_drop(key)


# ---- small in-memory cache for trained models (avoids downloading a model from R2 for every prediction)
_artifacts: dict[str, object] = {}
_lock = threading.Lock()


def _artifact_cache_drop(key: str) -> None:
    with _lock:
        _artifacts.pop(key, None)


def cached_artifact(stored: str, loader):
    key = _key(stored)
    with _lock:
        if key in _artifacts:
            return _artifacts[key]
    value = loader(read_file(stored))
    with _lock:
        if len(_artifacts) >= 16:
            _artifacts.pop(next(iter(_artifacts)))
        _artifacts[key] = value
    return value
