"""Files attached to chat messages (ChatGPT-style): read immediately, used for the answer and follow-ups,
private to their owner, and not added to the knowledge base."""
from app.engines.rag.assistant import excerpt_for

NOTES = (b"Learnix Trading Notes\n\nSwing trading holds positions for several days to capture short-term price moves.\n\n"
         b"Risk management: never risk more than 2 percent of the account on one trade and always place a stop-loss order.")


def _attach(client, headers, name="trading-notes.txt", data=NOTES):
    return client.post("/api/chat/attachments", files=[("files", (name, data, "text/plain"))], headers=headers)


def test_attach_then_ask_uses_the_file(client, viewer):
    r = _attach(client, viewer)
    assert r.status_code == 201, r.text
    meta = r.json()["accepted"][0]
    assert meta["filename"] == "trading-notes.txt" and meta["chars"] > 50
    r = client.post("/api/chat/message", json={"message": "How much should I risk on one trade?", "attachment_ids": [meta["id"]]},
                    headers=viewer)
    assert r.status_code == 200, r.text
    body = r.json()
    first = body["message"]["sources"][0]
    assert first["attachment"] and first["title"] == "trading-notes.txt" and first["category"] == "Attached file"
    assert "2 percent" in body["message"]["content"]  # built-in mode answers from the file

    conv = client.get(f"/api/chat/conversations/{body['conversation']['id']}", headers=viewer).json()
    user_msg = conv["messages"][0]
    assert user_msg["attachments"][0]["filename"] == "trading-notes.txt"

    # Follow-up without re-attaching still sees the file
    r2 = client.post("/api/chat/message", json={"message": "What is swing trading?", "conversation_id": body["conversation"]["id"]},
                     headers=viewer)
    assert r2.json()["message"]["sources"][0].get("attachment") is True
    assert "several days" in r2.json()["message"]["content"]


def test_attachments_are_private(client, viewer, analyst):
    a_id = _attach(client, viewer).json()["accepted"][0]["id"]
    r = client.post("/api/chat/message", json={"message": "What do my notes say about risk?", "attachment_ids": [a_id]},
                    headers=analyst)
    assert r.status_code == 200
    assert not any(s.get("attachment") for s in r.json()["message"]["sources"])  # someone else's file is ignored


def test_attachment_does_not_enter_knowledge_base(client, viewer, admin):
    _attach(client, viewer, name="private-plan.txt", data=b"Zebracorn launch plan: ship the zebracorn widget in March.")
    hits = client.post("/api/knowledge/search", json={"query": "zebracorn widget launch"}, headers=admin).json()
    assert not any("zebracorn" in (h.get("excerpt") or "").lower() for h in hits.get("results", hits if isinstance(hits, list) else []))


def test_rejects_bad_files(client, viewer):
    r = _attach(client, viewer, name="virus.exe", data=b"MZ...")
    assert r.status_code == 201 and r.json()["accepted"] == [] and "can't read" in r.json()["rejected"][0]["error"]
    r = _attach(client, viewer, name="fake.pdf", data=b"not really a pdf")
    assert r.json()["accepted"] == [] and r.json()["rejected"]
    r = client.post("/api/chat/attachments", files=[("files", (f"f{i}.txt", b"hello world", "text/plain")) for i in range(6)],
                    headers=viewer)
    assert r.status_code == 400


def test_long_file_keeps_opening_and_relevant_part():
    filler = "\n\n".join(f"Paragraph {i} talks about weather and gardening and cooking." for i in range(400))
    text = "Report title: Quarterly review.\n\n" + filler + "\n\nThe stop-loss rule limits each trade's loss to 2 percent.\n\n" + filler
    out = excerpt_for(text, "What is the stop-loss rule?", 3000)
    assert len(out) <= 3200 and out.startswith("Report title") and "stop-loss rule" in out and "[...]" in out
    assert excerpt_for("short file", "anything", 3000) == "short file"


# ---------------------------------------------------------------- more file types
import io
import zipfile

from app.core.config import get_settings
from app.engines.rag import llm


def _xlsx_bytes():
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Sales"
    ws.append(["Month", "Revenue"])
    for m, v in (("Jan", 1200), ("Feb", 1850), ("Mar", 2400)):
        ws.append([m, v])
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _pptx_bytes():
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for n, text in ((1, "Quarterly Review"), (2, "Revenue grew 40% in Q3")):
            z.writestr(f"ppt/slides/slide{n}.xml",
                       f'<p:sld xmlns:a="a" xmlns:p="p"><a:p><a:r><a:t>{text}</a:t></a:r></a:p></p:sld>')
    return out.getvalue()


def _png_bytes():
    from PIL import Image
    out = io.BytesIO()
    Image.new("RGBA", (3000, 1500), (200, 150, 30, 255)).save(out, "PNG")
    return out.getvalue()


def test_many_file_types_are_read(client, viewer):
    files = [("files", ("sales.xlsx", _xlsx_bytes(), "application/octet-stream")),
             ("files", ("deck.pptx", _pptx_bytes(), "application/octet-stream")),
             ("files", ("logo.svg", b'<svg xmlns="http://www.w3.org/2000/svg"><circle r="4"/></svg>', "image/svg+xml")),
             ("files", ("script.py", b"def add(a, b):\n    return a + b\n", "text/x-python"))]
    r = client.post("/api/chat/attachments", files=files, headers=viewer)
    body = r.json()
    assert r.status_code == 201 and not body["rejected"], body
    kinds = {a["filename"]: a["kind"] for a in body["accepted"]}
    assert kinds == {"sales.xlsx": "xlsx", "deck.pptx": "pptx", "logo.svg": "svg", "script.py": "py"}
    ids = {a["filename"]: a["id"] for a in body["accepted"]}
    ans = client.post("/api/chat/message", json={"message": "What was the revenue in Feb?", "attachment_ids": [ids["sales.xlsx"]]},
                      headers=viewer).json()["message"]["content"]
    assert "1850" in ans
    ans = client.post("/api/chat/message", json={"message": "How much did revenue grow in Q3?", "attachment_ids": [ids["deck.pptx"]]},
                      headers=viewer).json()["message"]["content"]
    assert "40%" in ans


def test_image_is_resized_and_sent_to_vision_model(client, viewer, monkeypatch):
    r = client.post("/api/chat/attachments", files=[("files", ("chart.png", _png_bytes(), "image/png"))], headers=viewer)
    meta = r.json()["accepted"][0]
    assert meta["kind"] == "image" and meta["image"] is True

    # Built-in mode (no keys) says plainly that it can't see images
    s = get_settings()
    for k in ("groq_api_keys", "groq_api_key", "gemini_api_keys", "gemini_api_key", "anthropic_api_key", "anthropic_api_keys"):
        monkeypatch.setattr(s, k, None)
    monkeypatch.setattr(s, "llm_provider", "auto")
    for k in ("GROQ_API_KEY", "GEMINI_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    ans = client.post("/api/chat/message", json={"message": "What is in this picture?", "attachment_ids": [meta["id"]]},
                      headers=viewer).json()["message"]["content"]
    assert "can't view images" in ans

    # With a Gemini key, the image goes to Gemini as inline data (resized JPEG)
    monkeypatch.setattr(s, "gemini_api_keys", "AIzaTestKey1234")
    monkeypatch.setattr(s, "llm_order", "gemini")
    llm.reset_key_pools()
    seen = {}

    class R:
        status_code = 200
        headers = {}
        text = ""
        def json(self):
            return {"candidates": [{"content": {"parts": [{"text": "A gold rectangle."}]}, "finishReason": "STOP"}]}

    def fake_post(url, headers=None, json=None, timeout=None, **kw):
        seen["body"] = json
        return R()
    monkeypatch.setattr(llm.httpx, "post", fake_post)
    out = client.post("/api/chat/message", json={"message": "Describe it", "attachment_ids": [meta["id"]]}, headers=viewer).json()
    assert out["message"]["content"] == "A gold rectangle." and out["message"]["mode"].startswith("gemini:")
    parts = seen["body"]["contents"][-1]["parts"]
    img = parts[0]["inline_data"]
    assert img["mime_type"] == "image/jpeg"
    import base64
    from PIL import Image
    w, h = Image.open(io.BytesIO(base64.b64decode(img["data"]))).size
    assert max(w, h) <= 1600  # 3000px original was shrunk
    assert "chart.png" in parts[-1]["text"]
    llm.reset_key_pools()


def test_knowledge_base_learns_from_excel(client, analyst):
    r = client.post("/api/acquisition/upload", files=[("files", ("kb-sales.xlsx", _xlsx_bytes(), "application/octet-stream"))],
                    headers=analyst)
    assert r.status_code == 202 and r.json()["accepted"] and not r.json()["rejected"], r.text
