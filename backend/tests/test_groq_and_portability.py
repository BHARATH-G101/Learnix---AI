"""Groq answer provider (HTTP faked) and portable data paths (database moved to another computer)."""
import json

from sqlalchemy import text

from app.core.config import get_settings
from app.core.database import engine
from app.core.paths import portable, resolve_stored, to_stored
from app.engines.rag import llm

SOURCES = [{"rank": 1, "title": "Policy", "category": "Technology", "full_text": "Passwords must be at least 12 characters long."}]


class _Resp:
    def __init__(self, status, body):
        self.status_code, self._body = status, body
        self.text = json.dumps(body)
        self.headers, self.content = {}, self.text.encode()

    def json(self):
        return self._body


def _groq_env(monkeypatch, key="gsk_test_key", provider="auto"):
    s = get_settings()
    monkeypatch.setattr(s, "groq_api_key", key)
    monkeypatch.setattr(s, "llm_provider", provider)
    monkeypatch.setattr(s, "anthropic_api_key", None)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setitem(llm._groq_model_override, "model", None)


def test_groq_answers_with_citations(monkeypatch):
    _groq_env(monkeypatch)
    seen = {}

    def fake_post(url, headers=None, json=None, timeout=None):
        seen.update(url=url, auth=headers["Authorization"], model=json["model"], system=json["messages"][0]["content"])
        return _Resp(200, {"choices": [{"message": {"content": "Passwords need 12+ characters [1]."}}]})
    monkeypatch.setattr(llm.httpx, "post", fake_post)
    assert llm.active_provider() == "groq"
    answer, mode = llm.generate("How long must passwords be?", [], SOURCES)
    assert answer.endswith("[1].") and mode == "groq:llama-3.3-70b-versatile"
    assert seen["url"].endswith("/chat/completions") and seen["auth"] == "Bearer gsk_test_key" and "Learnix" in seen["system"]
    st = llm.provider_status()
    assert st["active"] == "groq" and st["generative"] and st["groq_key_configured"]


def test_groq_retired_model_switches_automatically(monkeypatch):
    _groq_env(monkeypatch)
    calls = []

    def fake_post(url, headers=None, json=None, timeout=None):
        calls.append(json["model"])
        if json["model"] == "llama-3.3-70b-versatile":
            return _Resp(400, {"error": {"code": "model_decommissioned", "message": "The model has been decommissioned"}})
        return _Resp(200, {"choices": [{"message": {"content": "OK [1]"}}]})

    def fake_get(url, headers=None, timeout=None):
        return _Resp(200, {"data": [{"id": "whisper-large-v3", "active": True}, {"id": "llama-guard-4", "active": True},
                                    {"id": "openai/gpt-oss-120b", "active": True}, {"id": "llama-4-maverick-17b", "active": True}]})
    monkeypatch.setattr(llm.httpx, "post", fake_post)
    monkeypatch.setattr(llm.httpx, "get", fake_get)
    answer, mode = llm.generate("q?", [], SOURCES)
    assert answer == "OK [1]" and calls == ["llama-3.3-70b-versatile", "llama-4-maverick-17b"] and mode == "groq:llama-4-maverick-17b"


def test_groq_bad_key_falls_back_to_extractive(monkeypatch):
    _groq_env(monkeypatch)
    monkeypatch.setattr(llm.httpx, "post", lambda *a, **k: _Resp(401, {"error": {"message": "Invalid API Key"}}))
    answer, mode = llm.generate("How long must passwords be?", [], SOURCES)
    assert mode.startswith("extractive (fallback: groq") and "12 characters" in answer


def test_no_keys_means_extractive(monkeypatch):
    _groq_env(monkeypatch, key=None)
    monkeypatch.setattr(llm, "ollama_available", lambda: False)
    assert llm.active_provider() == "extractive"


# ------------------------------------------------------------------ portable paths
def test_path_helpers():
    data = get_settings().data_dir
    assert to_stored(data / "uploads" / "a.pdf") == "uploads/a.pdf"
    assert resolve_stored("uploads/a.pdf") == data / "uploads" / "a.pdf"
    # Full paths written on other computers / folders map onto this DATA_DIR
    assert resolve_stored(r"C:\Users\someone\Desktop\learnix\backend\data\models\model_3.joblib") == data / "models" / "model_3.joblib"
    assert resolve_stored("/home/pat/learnix/backend/data/datasets/x.csv") == data / "datasets" / "x.csv"
    assert portable(r"D:\old\backend\data\uploads\b.txt") == "uploads/b.txt"
    assert resolve_stored(None) is None


def test_database_moved_to_another_laptop(client, analyst):
    csv = b"x,y,label\n" + b"".join(f"{i},{i*2 % 7},{'a' if i % 3 else 'b'}\n".encode() for i in range(60))
    ds = client.post("/api/ml/datasets", files={"file": ("move.csv", csv, "text/csv")}, headers=analyst).json()
    m = client.post("/api/ml/train", json={"dataset_id": ds["id"], "task": "classification", "algorithm": "random_forest",
                                            "target": "label"}, headers=analyst).json()
    with engine.begin() as conn:
        stored_ds = conn.execute(text("SELECT stored_path FROM datasets WHERE id=:i"), {"i": ds["id"]}).scalar()
        stored_m = conn.execute(text("SELECT artifact_path FROM ml_models WHERE id=:i"), {"i": m["id"]}).scalar()
    assert stored_ds.startswith("datasets/") and stored_m.startswith("models/")  # relative, portable
    # Simulate a database copied from another laptop: full paths on a different drive/user.
    with engine.begin() as conn:
        conn.execute(text("UPDATE datasets SET stored_path=:p WHERE id=:i"),
                     {"p": r"E:\OtherLaptop\Users\pat\learnix\backend\data" + "\\" + stored_ds.replace("/", "\\"), "i": ds["id"]})
        conn.execute(text("UPDATE ml_models SET artifact_path=:p WHERE id=:i"),
                     {"p": "/home/pat/learnix/backend/data/" + stored_m, "i": m["id"]})
    # Still works before any migration...
    assert client.post(f"/api/ml/models/{m['id']}/predict", json={"rows": [{"x": 4, "y": 1}]}, headers=analyst).status_code == 200
    assert client.post("/api/ml/train", json={"dataset_id": ds["id"], "task": "classification", "algorithm": "logistic_regression",
                                              "target": "label"}, headers=analyst).status_code == 201
    # ...and the start-up migration rewrites them as relative paths.
    from app.core.database import _make_paths_portable
    _make_paths_portable()
    with engine.begin() as conn:
        assert conn.execute(text("SELECT stored_path FROM datasets WHERE id=:i"), {"i": ds["id"]}).scalar() == stored_ds
        assert conn.execute(text("SELECT artifact_path FROM ml_models WHERE id=:i"), {"i": m["id"]}).scalar() == stored_m
