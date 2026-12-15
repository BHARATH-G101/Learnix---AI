"""Per-message AI choice (Fast = Groq, Best = Gemini), image generation with Gemini, and PDF download of answers.
All provider HTTP is faked."""
import base64
import io

import pytest

from app.core.config import get_settings
from app.engines.rag import imagegen, llm


class _Resp:
    def __init__(self, status, body):
        self.status_code, self._body, self.headers, self.text = status, body, {}, str(body)

    def json(self):
        return self._body


def _png_b64():
    from PIL import Image
    out = io.BytesIO()
    Image.new("RGB", (64, 64), (230, 180, 40)).save(out, "PNG")
    return base64.b64encode(out.getvalue()).decode()


@pytest.fixture()
def providers(monkeypatch):
    s = get_settings()
    for k, v in {"llm_provider": "auto", "llm_order": "groq,gemini", "groq_api_keys": "gsk_fast1111", "groq_api_key": None,
                 "gemini_api_keys": "AIzaGood2222", "gemini_api_key": None, "anthropic_api_key": None,
                 "anthropic_api_keys": None}.items():
        monkeypatch.setattr(s, k, v)
    for k in ("GROQ_API_KEY", "GEMINI_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setitem(imagegen._model_override, "model", None)
    llm.reset_key_pools()
    calls = []

    def fake_post(url, headers=None, json=None, timeout=None, **kw):
        calls.append({"url": url, "json": json})
        if "groq.com" in url:
            return _Resp(200, {"choices": [{"message": {"content": "Fast answer from Groq."}}]})
        if "image" in url:  # Gemini image model
            return _Resp(200, {"candidates": [{"content": {"parts": [
                {"text": "A golden robot reading a book."},
                {"inlineData": {"mimeType": "image/png", "data": _png_b64()}}]}, "finishReason": "STOP"}]})
        return _Resp(200, {"candidates": [{"content": {"parts": [{"text": "Detailed answer from Gemini."}]}, "finishReason": "STOP"}]})
    monkeypatch.setattr(llm.httpx, "post", fake_post)
    monkeypatch.setattr(imagegen.httpx, "post", fake_post)
    yield calls
    llm.reset_key_pools()


def test_fast_uses_groq_and_best_uses_gemini_in_one_chat(client, viewer, providers):
    r = client.post("/api/chat/message", json={"message": "Explain swing trading briefly", "mode": "fast"}, headers=viewer).json()
    assert r["message"]["content"] == "Fast answer from Groq." and r["message"]["mode"].startswith("groq:")
    conv = r["conversation"]["id"]
    r2 = client.post("/api/chat/message", json={"message": "Now explain it in depth", "mode": "quality", "conversation_id": conv},
                     headers=viewer).json()
    assert r2["message"]["content"] == "Detailed answer from Gemini." and r2["message"]["mode"].startswith("gemini:")
    gem = [c for c in providers if "generativelanguage" in c["url"]][-1]
    assert gem["json"]["generationConfig"]["maxOutputTokens"] == 9000  # Best mode allows longer answers
    r3 = client.post("/api/chat/message", json={"message": "Summarise", "mode": "auto", "conversation_id": conv}, headers=viewer).json()
    assert r3["message"]["mode"].startswith("groq:")  # auto follows LLM_ORDER


def test_image_mode_and_auto_intent_generate_pictures(client, viewer, analyst, providers):
    r = client.post("/api/chat/message", json={"message": "a golden robot reading", "mode": "image"}, headers=viewer).json()
    m = r["message"]
    assert m["mode"].startswith("gemini-image:") and m["content"] == "A golden robot reading a book."
    att = m["attachments"][0]
    assert att["kind"] == "generated" and att["image"]
    img = client.get(f"/api/chat/attachments/{att['id']}/image", headers=viewer)
    assert img.status_code == 200 and img.headers["content-type"] == "image/png" and img.content[:4] == b"\x89PNG"
    assert client.get(f"/api/chat/attachments/{att['id']}/image", headers=analyst).status_code == 404  # private

    r2 = client.post("/api/chat/message", json={"message": "Generate an image of a sunset over mountains"}, headers=viewer).json()
    assert r2["message"]["mode"].startswith("gemini-image:")  # Auto noticed the request
    body = [c for c in providers if "image" in c["url"]][-1]["json"]
    assert body["generationConfig"]["responseModalities"] == ["TEXT", "IMAGE"]


def test_image_without_gemini_key_explains(client, viewer, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "gemini_api_keys", None)
    monkeypatch.setattr(s, "gemini_api_key", None)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    r = client.post("/api/chat/message", json={"message": "a cat", "mode": "image"}, headers=viewer).json()
    assert "GEMINI_API_KEYS" in r["message"]["content"] and r["message"]["mode"] == "image (unavailable)"


def test_image_quota_refusal_is_friendly(client, viewer, providers, monkeypatch):
    monkeypatch.setattr(imagegen.httpx, "post", lambda *a, **k: _Resp(429, {"error": {"status": "RESOURCE_EXHAUSTED"}}))
    r = client.post("/api/chat/message", json={"message": "a cat", "mode": "image"}, headers=viewer).json()
    assert "no free tier" in r["message"]["content"]


def test_answer_downloads_as_pdf(client, viewer, analyst, providers, monkeypatch):
    rich = ("### Swing trading plan\n\nHold for **several days** [1].\n\n| Step | Rule |\n|---|---|\n| Entry | Trend up |\n"
            "| Risk | Max 2% |\n\n- Pick a setup\n- Set a stop\n\n```mermaid\nflowchart TD\n A-->B\n```\n\n"
            '```chart\n{"type":"bar","title":"Revenue","data":[{"label":"Jan","Revenue":1200}]}\n```\n\n> Stay disciplined.')
    monkeypatch.setattr(llm.httpx, "post", lambda *a, **k: _Resp(200, {"choices": [{"message": {"content": rich}}]}))
    r = client.post("/api/chat/message", json={"message": "Make my trading notes as a PDF", "mode": "fast"}, headers=viewer).json()
    pdf = client.get(f"/api/chat/messages/{r['message']['id']}/pdf", headers=viewer)
    assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf" and pdf.content[:4] == b"%PDF"
    assert len(pdf.content) > 1500
    assert client.get(f"/api/chat/messages/{r['message']['id']}/pdf", headers=analyst).status_code == 404

    im = client.post("/api/chat/message", json={"message": "a robot", "mode": "image"}, headers=viewer).json()
    pdf2 = client.get(f"/api/chat/messages/{im['message']['id']}/pdf", headers=viewer)
    assert pdf2.status_code == 200 and b"/Image" in pdf2.content  # the generated picture is embedded


def _attach_png(client, headers):
    r = client.post("/api/chat/attachments", headers=headers,
                    files=[("files", ("chart.png", base64.b64decode(_png_b64()), "image/png"))])
    return r.json()["accepted"][0]["id"]


def test_image_question_saves_long_labels(client, viewer, providers, monkeypatch):
    """PostgreSQL enforces column lengths: Groq's vision model name and the all-failed label must both fit."""
    r = client.post("/api/chat/message", headers=viewer,
                    json={"message": "Describe this chart", "mode": "fast", "attachment_ids": [_attach_png(client, viewer)]})
    assert r.status_code == 200, r.text
    assert r.json()["message"]["mode"] == f"groq:{get_settings().groq_vision_model}"

    monkeypatch.setattr(llm.httpx, "post", lambda *a, **k: _Resp(400, {"error": {"message": "not supported"}}))
    r = client.post("/api/chat/message", headers=viewer,
                    json={"message": "Describe this chart", "mode": "quality", "attachment_ids": [_attach_png(client, viewer)]})
    assert r.status_code == 200, r.text
    assert r.json()["message"]["mode"].startswith("extractive (fallback:")
    assert "can't view images" in r.json()["message"]["content"]


def test_attached_text_with_null_characters(client, viewer):
    """PostgreSQL text can't hold NUL characters, which some PDFs and exports contain."""
    data = b"Stop loss rules. " * 400 + b"\x00 end"
    r = client.post("/api/chat/attachments", headers=viewer, files=[("files", ("notes.txt", data, "text/plain"))])
    assert r.status_code == 201 and r.json()["accepted"], r.text


def test_retired_groq_image_model_is_replaced(client, viewer, providers, monkeypatch):
    monkeypatch.setitem(llm._groq_vision_override, "model", None)
    old = get_settings().groq_vision_model

    def post(url, headers=None, json=None, timeout=None, **kw):
        if json["model"] == old:
            return _Resp(404, {"error": {"code": "model_not_found"}})
        return _Resp(200, {"choices": [{"message": {"content": "An upward trend."}}]})
    monkeypatch.setattr(llm.httpx, "post", post)
    monkeypatch.setattr(llm.httpx, "get", lambda *a, **k: _Resp(200, {"data": [{"id": "llama-guard-4"}, {"id": "acme/new-vision-model"}]}))
    r = client.post("/api/chat/message", headers=viewer,
                    json={"message": "Trend?", "mode": "fast", "attachment_ids": [_attach_png(client, viewer)]}).json()
    assert r["message"]["content"] == "An upward trend." and r["message"]["mode"] == "groq:acme/new-vision-model"


def test_existing_postgres_label_column_is_widened(client):
    from sqlalchemy import inspect, text

    from app.core.database import engine, init_db
    if engine.dialect.name != "postgresql":
        pytest.skip("PostgreSQL only")
    with engine.begin() as c:
        c.execute(text("DELETE FROM messages WHERE length(mode) > 40"))
        c.execute(text("ALTER TABLE messages ALTER COLUMN mode TYPE VARCHAR(40)"))
    init_db()
    assert next(c for c in inspect(engine).get_columns("messages") if c["name"] == "mode")["type"].length == 200


def test_failure_reasons_are_shown_without_keys(client, viewer, providers, monkeypatch):
    def post(url, headers=None, json=None, timeout=None, **kw):
        if "groq.com" in url:
            return _Resp(400, {"error": {"message": "bad image"}})
        return _Resp(403, {"error": {"message": "API not enabled for AIzaGood2222"}})
    monkeypatch.setattr(llm.httpx, "post", post)
    r = client.post("/api/chat/message", headers=viewer,
                    json={"message": "Trend?", "mode": "quality", "attachment_ids": [_attach_png(client, viewer)]}).json()
    text = r["message"]["content"]
    assert "**Gemini:** the API key was refused" in text and "**Groq:** the AI model isn't available" in text
    errs = client.get("/api/system/status", headers=viewer).json()["llm"]["last_errors"]
    assert "API not enabled" in errs["gemini"]["detail"] and "AIzaGood2222" not in str(errs)


def test_thinking_text_is_removed():
    assert llm._without_thinking("<think>hmm, candles</think>\n\nUptrend.") == "Uptrend."
    assert llm._without_thinking("<think>cut off") == ""
