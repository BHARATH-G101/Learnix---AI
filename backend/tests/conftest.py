import os
import shutil
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="learnix-test-"))
# Set TEST_DATABASE_URL=postgresql+psycopg://... to run the whole suite on PostgreSQL (it is wiped first).
_PG = os.environ.get("TEST_DATABASE_URL")
if _PG and _PG.startswith(("postgresql://", "postgres://")):
    _PG = "postgresql+psycopg://" + _PG.split("://", 1)[1]
if _PG:
    from sqlalchemy import create_engine, text

    with create_engine(_PG).begin() as _c:
        _c.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
        _c.execute(text("CREATE SCHEMA public"))
os.environ.update({
    "ENVIRONMENT": "test",
    "DATABASE_URL": _PG or f"sqlite:///{(_TMP / 'test.db').as_posix()}",
    "DATA_DIR": str(_TMP / "data"),
    "EMBEDDING_BACKEND": "hashing",
    "LLM_PROVIDER": "extractive",
    "RATE_LIMIT_AUTH_PER_MINUTE": "1000",
    "RATE_LIMIT_API_PER_MINUTE": "100000",
    "FRONTEND_DIST": str(_TMP / "no-frontend"),
    "SECRET_KEY": "test-secret-key-that-is-long-enough-for-hs256-signing",
})

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

SAMPLES = Path(__file__).resolve().parents[2] / "samples"


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c
    shutil.rmtree(_TMP, ignore_errors=True)


def _register(client, email, name="Test User", password="Passw0rd!x"):
    r = client.post("/api/auth/register", json={"email": email, "full_name": name, "password": password})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}, r.json()["user"]


@pytest.fixture(scope="session")
def admin(client):
    headers, user = _register(client, "admin@example.com", "Admin User")
    assert user["role"] == "admin"  # first registered user becomes admin
    return headers


@pytest.fixture(scope="session")
def analyst(client, admin):
    headers, user = _register(client, "analyst@example.com", "Ana Lyst")
    assert user["role"] == "analyst"
    return headers


@pytest.fixture(scope="session")
def viewer(client, admin):
    headers, user = _register(client, "viewer@example.com", "Vee Viewer")
    r = client.patch(f"/api/users/{user['id']}", json={"role": "viewer"}, headers=admin)
    assert r.status_code == 200
    # Token embeds the role claim, but authorization reads the role from the DB, so the same token works.
    return headers


@pytest.fixture(scope="session")
def knowledge_loaded(client, analyst):
    files = []
    for name in ("machine_learning_fundamentals.txt", "renewable_energy_overview.md", "it_security_policy.txt",
                 "customer_retention_playbook.pdf", "employee_onboarding_guide.docx"):
        files.append(("files", (name, (SAMPLES / "knowledge" / name).read_bytes())))
    r = client.post("/api/acquisition/upload", files=files, headers=analyst)
    assert r.status_code == 202, r.text
    assert len(r.json()["accepted"]) == 5
    return r.json()["accepted"]
