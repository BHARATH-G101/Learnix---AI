def test_chat_uses_retrieved_knowledge(client, analyst, knowledge_loaded):
    r = client.post("/api/chat/message", json={"message": "How many characters must a password have?"},
                    headers=analyst)
    assert r.status_code == 200
    msg = r.json()["message"]
    assert msg["mode"] == "extractive"
    assert msg["sources"], "answer should cite knowledge-base sources"
    assert "12 characters" in msg["content"]
    conv_id = r.json()["conversation"]["id"]

    # follow-up question relies on conversation context
    r2 = client.post("/api/chat/message", json={"message": "And what about MFA?", "conversation_id": conv_id},
                     headers=analyst)
    assert "authentication" in r2.json()["message"]["content"].lower()

    conv = client.get(f"/api/chat/conversations/{conv_id}", headers=analyst).json()
    assert len(conv["messages"]) == 4


def test_chat_without_relevant_knowledge(client, analyst, knowledge_loaded):
    r = client.post("/api/chat/message", json={"message": "zxqv blorp frumious bandersnatch"}, headers=analyst)
    msg = r.json()["message"]
    assert not msg["sources"]
    assert "couldn't find" in msg["content"]


def test_feedback_and_isolation(client, analyst, admin, knowledge_loaded):
    r = client.post("/api/chat/message", json={"message": "What is solar power?"}, headers=analyst)
    mid, cid = r.json()["message"]["id"], r.json()["conversation"]["id"]
    assert client.post(f"/api/chat/messages/{mid}/feedback", json={"rating": 1}, headers=analyst).json()["feedback"] == 1
    # another user cannot read this conversation
    assert client.get(f"/api/chat/conversations/{cid}", headers=admin).status_code == 404
    dash = client.get("/api/dashboard", headers=analyst).json()
    assert dash["totals"]["feedback_helpful"] >= 1
    assert dash["totals"]["ai_interactions"] >= 3
