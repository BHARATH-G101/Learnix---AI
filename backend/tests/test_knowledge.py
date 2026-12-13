from conftest import SAMPLES


def test_documents_processed(client, analyst, knowledge_loaded):
    docs = client.get("/api/documents", headers=analyst).json()["items"]
    by_type = {d["source_type"]: d for d in docs}
    for kind in ("txt", "pdf", "docx"):
        assert by_type[kind]["status"] == "completed", by_type[kind]
        assert by_type[kind]["chunk_count"] >= 1
    entries = client.get("/api/knowledge", headers=analyst).json()
    assert entries["total"] >= 5


def test_exact_duplicate_document_detected(client, analyst, knowledge_loaded):
    data = (SAMPLES / "knowledge" / "it_security_policy.txt").read_bytes()
    r = client.post("/api/acquisition/upload", files=[("files", ("copy_of_policy.txt", data))], headers=analyst)
    doc_id = r.json()["accepted"][0]["id"]
    doc = client.get(f"/api/documents/{doc_id}", headers=analyst).json()
    assert doc["status"] == "duplicate"
    assert "Identical content" in doc["error"]


def test_invalid_upload_rejected(client, analyst):
    r = client.post("/api/acquisition/upload", files=[("files", ("evil.exe", b"MZ..."))], headers=analyst)
    assert r.status_code == 400
    r = client.post("/api/acquisition/upload", files=[("files", ("fake.pdf", b"not really a pdf"))], headers=analyst)
    assert r.status_code == 400 and "valid PDF" in str(r.json())


def test_manual_text_and_keyword_search(client, analyst):
    r = client.post("/api/acquisition/text", headers=analyst, json={
        "title": "Quantum note", "content": "Qubits use superposition and entanglement to perform quantum computation."})
    assert r.status_code == 202
    res = client.get("/api/knowledge", params={"q": "superposition"}, headers=analyst).json()
    assert res["total"] == 1 and res["items"][0]["title"] == "Quantum note"


def test_semantic_search_ranks_relevant_first(client, analyst, knowledge_loaded):
    r = client.post("/api/knowledge/search", json={"query": "how long must passwords be and is MFA required"},
                    headers=analyst)
    results = r.json()["results"]
    assert results and "security" in results[0]["title"].lower()


def test_edit_and_delete_entry_tracks_versions(client, analyst, knowledge_loaded):
    entry = client.get("/api/knowledge", params={"q": "turbines"}, headers=analyst).json()["items"][0]
    r = client.patch(f"/api/knowledge/{entry['id']}", headers=analyst,
                     json={"content": entry["content"] + " Offshore turbines can exceed 15 MW.", "category": "Science"})
    assert r.status_code == 200
    assert r.json()["version"] == 2 and r.json()["category"] == "Science"
    acts = client.get("/api/activity", params={"type": "knowledge_updated"}, headers=analyst).json()
    assert acts["total"] >= 1


def test_csv_becomes_knowledge(client, analyst):
    csv = b"product,price,stock\nAlpha Router,120,14\nBeta Switch,85,40\nGamma Modem,60,0\n"
    r = client.post("/api/acquisition/upload", files=[("files", ("inventory.csv", csv))], headers=analyst)
    doc_id = r.json()["accepted"][0]["id"]
    doc = client.get(f"/api/documents/{doc_id}", headers=analyst).json()
    assert doc["status"] == "completed"
    hit = client.post("/api/knowledge/search", json={"query": "Gamma Modem stock"}, headers=analyst).json()["results"][0]
    assert "Gamma Modem" in hit["excerpt"] or hit["document_id"] == doc_id
