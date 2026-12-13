"""Admin-controlled sign-up: open, approval, closed; admin-created accounts; anomaly 'auto' rate."""
import pandas as pd

from app.api.routes import auth as auth_routes


def _mode(client, admin, mode):
    r = client.put("/api/admin/settings", json={"registration_mode": mode}, headers=admin)
    assert r.status_code == 200 and r.json()["registration_mode"] == mode


def test_approval_mode(client, admin):
    _mode(client, admin, "approval")
    try:
        assert client.get("/api/auth/providers").json()["registration"] == "approval"
        r = client.post("/api/auth/register", json={"email": "waiting@example.com", "full_name": "Wait Ing", "password": "Passw0rd!x"})
        assert r.status_code == 202 and r.json()["pending"] is True and "access_token" not in r.json()
        r = client.post("/api/auth/login", json={"email": "waiting@example.com", "password": "Passw0rd!x"})
        assert r.status_code == 403 and "approval" in r.json()["detail"]
        u = next(u for u in client.get("/api/users", headers=admin).json() if u["email"] == "waiting@example.com")
        assert u["approval_pending"] is True and u["is_active"] is False
        # Approve = enable
        r = client.patch(f"/api/users/{u['id']}", json={"is_active": True}, headers=admin)
        assert r.json()["approval_pending"] is False and r.json()["is_active"] is True
        assert client.post("/api/auth/login", json={"email": "waiting@example.com", "password": "Passw0rd!x"}).status_code == 200
    finally:
        _mode(client, admin, "open")


def test_closed_mode_and_admin_created_accounts(client, admin, analyst, monkeypatch):
    _mode(client, admin, "closed")
    try:
        r = client.post("/api/auth/register", json={"email": "nope@example.com", "full_name": "No Pe", "password": "Passw0rd!x"})
        assert r.status_code == 403 and "closed" in r.json()["detail"]
        # Google sign-up is closed too, but an existing account could still sign in with Google.
        monkeypatch.setattr(auth_routes, "google_client_id", lambda: "x.apps.googleusercontent.com")
        monkeypatch.setattr(auth_routes, "verify_credential",
                            lambda c: {"sub": "g-closed", "email": "newgoogle@example.com", "email_verified": True, "iss": "accounts.google.com"})
        assert client.post("/api/auth/google", json={"credential": "x" * 40}).status_code == 403
        # Admin can still add people.
        r = client.post("/api/users", json={"email": "Added@Example.com", "full_name": "Added Person", "password": "Start12345", "role": "viewer"}, headers=admin)
        assert r.status_code == 201 and r.json()["email"] == "added@example.com" and r.json()["role"] == "viewer"
        assert client.post("/api/auth/login", json={"email": "added@example.com", "password": "Start12345"}).status_code == 200
        assert client.post("/api/users", json={"email": "added@example.com", "full_name": "Dup Dup", "password": "Start12345"}, headers=admin).status_code == 409
        assert client.post("/api/users", json={"email": "weak@example.com", "full_name": "Weak Pw", "password": "short"}, headers=admin).status_code == 422
        # Only admins manage these.
        assert client.post("/api/users", json={"email": "x@example.com", "full_name": "X X", "password": "Start12345"}, headers=analyst).status_code == 403
        assert client.put("/api/admin/settings", json={"registration_mode": "open"}, headers=analyst).status_code == 403
        assert client.put("/api/admin/settings", json={"registration_mode": "whatever"}, headers=admin).status_code == 422
    finally:
        _mode(client, admin, "open")
    assert client.post("/api/auth/register", json={"email": "reopened@example.com", "full_name": "Re Opened", "password": "Passw0rd!x"}).status_code == 201


def test_anomaly_auto_uses_label_rate_or_default():
    from app.engines.ml.trainer import train
    df = pd.read_csv("../samples/datasets/machine_sensors.csv")
    _, m = train(df, "anomaly", "isolation_forest", "is_fault", None, {})
    assert abs(m["anomaly_rate"] - df["is_fault"].mean()) < 0.01 and "is_fault" in m["contamination_source"]
    assert m["label_validation"]["precision"] > 0.8 and m["label_validation"]["recall"] > 0.8
    _, m = train(df.drop(columns=["is_fault"]), "anomaly", "isolation_forest", None, None, {})
    assert abs(m["anomaly_rate"] - 0.05) < 0.01
