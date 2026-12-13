"""Cloudflare R2 storage: exact S3 API calls (botocore Stubber, no network) and the app running on a fake bucket."""
import io
import time

import pytest
from botocore.response import StreamingBody
from botocore.stub import Stubber

from app.core import storage
from app.core.config import get_settings


def test_r2_client_requests():
    r2 = storage.R2Storage("acct123", "AKID", "SECRET", "learnix-files")
    assert r2.endpoint == "https://acct123.r2.cloudflarestorage.com"
    with Stubber(r2.client) as stub:
        stub.add_response("put_object", {}, {"Bucket": "learnix-files", "Key": "uploads/a.pdf", "Body": b"%PDF", "ContentType": "application/pdf"})
        stub.add_response("get_object", {"Body": StreamingBody(io.BytesIO(b"%PDF"), 4)}, {"Bucket": "learnix-files", "Key": "uploads/a.pdf"})
        stub.add_response("head_object", {}, {"Bucket": "learnix-files", "Key": "uploads/a.pdf"})
        stub.add_client_error("head_object", service_error_code="404", http_status_code=404)
        stub.add_client_error("get_object", service_error_code="NoSuchKey", http_status_code=404)
        stub.add_response("delete_object", {}, {"Bucket": "learnix-files", "Key": "uploads/a.pdf"})
        r2.put("uploads/a.pdf", b"%PDF", "application/pdf")
        assert r2.get("uploads/a.pdf") == b"%PDF"
        assert r2.exists("uploads/a.pdf") is True
        assert r2.exists("uploads/missing.pdf") is False
        with pytest.raises(storage.FileMissing):
            r2.get("uploads/missing.pdf")
        r2.delete("uploads/a.pdf")
        stub.assert_no_pending_responses()


class FakeR2:
    kind = "r2"
    description = "Cloudflare R2 (bucket 'fake')"

    def __init__(self):
        self.objects: dict[str, bytes] = {}

    def put(self, key, data, content_type=None):
        self.objects[key] = bytes(data)

    def get(self, key):
        if key not in self.objects:
            raise storage.FileMissing(key)
        return self.objects[key]

    def delete(self, key):
        self.objects.pop(key, None)

    def exists(self, key):
        return key in self.objects


@pytest.fixture()
def fake_r2(monkeypatch):
    bucket = FakeR2()
    monkeypatch.setattr(storage, "get_storage", lambda: bucket)
    storage._artifacts.clear()
    yield bucket
    storage._artifacts.clear()


def _wait_doc(client, h, doc_id):
    for _ in range(100):
        d = client.get(f"/api/documents/{doc_id}", headers=h).json()
        if d["status"] in ("completed", "failed", "duplicate"):
            return d
        time.sleep(0.1)
    return d


def test_app_stores_everything_in_r2(client, analyst, admin, fake_r2):
    data_dir = get_settings().data_dir
    # Knowledge upload -> stored in R2, processed from R2, nothing on the server disk
    text = b"Learnix R2 storage test. Quarterly retention targets were raised to ninety two percent across all regions."
    r = client.post("/api/acquisition/upload", files=[("files", ("r2-note.txt", text, "text/plain"))], headers=analyst)
    doc = r.json()["accepted"][0]
    doc = _wait_doc(client, analyst, doc["id"])
    assert doc["status"] == "completed", doc
    keys = [k for k in fake_r2.objects if k.startswith("uploads/")]
    assert len(keys) == 1 and fake_r2.objects[keys[0]] == text
    assert not (data_dir / keys[0]).exists()
    # Dataset + training + prediction -> dataset file and model file in R2
    csv = b"x,y,label\n" + b"".join(f"{i},{(i * 3) % 7},{'a' if i % 3 else 'b'}\n".encode() for i in range(80))
    ds = client.post("/api/ml/datasets", files={"file": ("r2.csv", csv, "text/csv")}, headers=analyst).json()
    m = client.post("/api/ml/train", json={"dataset_id": ds["id"], "task": "classification", "algorithm": "random_forest",
                                            "target": "label"}, headers=analyst).json()
    assert m["status"] == "ready"
    assert any(k.startswith("datasets/") for k in fake_r2.objects) and f"models/model_{m['id']}.joblib" in fake_r2.objects
    assert not (data_dir / f"models/model_{m['id']}.joblib").exists()
    storage._artifacts.clear()  # force the model to be downloaded from "R2" (like after a restart)
    assert client.post(f"/api/ml/models/{m['id']}/predict", json={"rows": [{"x": 3, "y": 2}]}, headers=analyst).status_code == 200
    # Deleting removes the objects from R2
    assert client.delete(f"/api/ml/models/{m['id']}", headers=analyst).status_code == 204
    assert f"models/model_{m['id']}.joblib" not in fake_r2.objects
    assert client.delete(f"/api/documents/{doc['id']}", headers=analyst).status_code == 204
    assert keys[0] not in fake_r2.objects
    # System status reports R2
    assert client.get("/api/system/status", headers=analyst).json()["storage"]["backend"] == "r2"


def test_files_from_before_r2_are_copied_on_first_read(fake_r2):
    p = get_settings().data_dir / "uploads" / "legacy-before-r2.txt"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"old local file")
    assert storage.read_file("uploads/legacy-before-r2.txt") == b"old local file"
    assert fake_r2.objects["uploads/legacy-before-r2.txt"] == b"old local file"


def test_upload_reports_storage_failure(client, analyst, monkeypatch):
    class Broken(FakeR2):
        def put(self, key, data, content_type=None):
            raise ConnectionError("R2 unreachable")
    monkeypatch.setattr(storage, "get_storage", lambda: Broken())
    r = client.post("/api/acquisition/upload", files=[("files", ("x.txt", b"some text that is long enough to be stored", "text/plain"))], headers=analyst)
    assert r.status_code == 400 and "Could not store" in str(r.json())
