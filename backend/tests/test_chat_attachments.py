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
    assert r.status_code == 201 and r.json()["accepted"] == [] and "Unsupported" in r.json()["rejected"][0]["error"]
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
