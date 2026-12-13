"""Google sign-in / sign-up. Google's signature check is replaced by a stub; everything around it is real."""
import pytest

from app.api.routes import auth as auth_routes
from app.services import google_auth


@pytest.fixture()
def google(monkeypatch):
    tokens: dict[str, dict] = {}

    def fake_verify(credential: str) -> dict:
        if credential not in tokens:
            raise google_auth.GoogleAuthError("Google sign-in could not be verified: bad token")
        return tokens[credential]

    monkeypatch.setattr(auth_routes, "google_client_id", lambda: "test-client.apps.googleusercontent.com")
    monkeypatch.setattr(auth_routes, "verify_credential", fake_verify)

    def issue(email, sub, name="Google User"):
        tok = f"tok-{sub}-" + "x" * 30
        tokens[tok] = {"iss": "accounts.google.com", "sub": sub, "email": email, "email_verified": True, "name": name}
        return tok
    return issue


def test_providers_reports_google_off_by_default(client, monkeypatch):
    # Off when no Client ID is configured (independent of the developer's own .env).
    monkeypatch.setattr(auth_routes, "google_client_id", lambda: None)
    assert client.get("/api/auth/providers").json()["google_client_id"] is None
    r = client.post("/api/auth/google", json={"credential": "x" * 40})
    assert r.status_code == 503


def test_google_signup_then_signin(client, admin, google):
    tok = google("new.person@gmail.com", "g-111", "New Person")
    r = client.post("/api/auth/google", json={"credential": tok})
    assert r.status_code == 200
    u = r.json()["user"]
    assert u["email"] == "new.person@gmail.com" and u["role"] == "analyst" and u["google_linked"] is True
    # Second time: same account, no duplicate.
    r2 = client.post("/api/auth/google", json={"credential": tok})
    assert r2.json()["user"]["id"] == u["id"]
    # The token works for the API.
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {r2.json()['access_token']}"}).json()
    assert me["email"] == "new.person@gmail.com"
    # Google-only account has no usable password.
    assert client.post("/api/auth/login", json={"email": "new.person@gmail.com", "password": "anything123"}).status_code == 401


def test_google_links_existing_password_account(client, admin, google):
    client.post("/api/auth/register", json={"email": "both@example.com", "full_name": "Both Ways", "password": "Passw0rd!x"})
    r = client.post("/api/auth/google", json={"credential": google("Both@Example.com", "g-222")})
    assert r.status_code == 200 and r.json()["user"]["email"] == "both@example.com" and r.json()["user"]["google_linked"]
    # Password sign-in still works for a linked account.
    assert client.post("/api/auth/login", json={"email": "both@example.com", "password": "Passw0rd!x"}).status_code == 200
    # A different Google account claiming the same email is refused.
    assert client.post("/api/auth/google", json={"credential": google("both@example.com", "g-999")}).status_code == 409


def test_google_rejects_bad_token_and_disabled_users(client, admin, google):
    assert client.post("/api/auth/google", json={"credential": "not-a-real-google-token-123"}).status_code == 401
    tok = google("blocked@gmail.com", "g-333")
    uid = client.post("/api/auth/google", json={"credential": tok}).json()["user"]["id"]
    assert client.patch(f"/api/users/{uid}", json={"is_active": False}, headers=admin).status_code == 200
    assert client.post("/api/auth/google", json={"credential": tok}).status_code == 403
    actions = [a["action"] for a in client.get("/api/audit", headers=admin).json()["items"]]
    assert "user.login_failed" in actions and "user.register" in actions


def test_real_verifier_rejects_forged_token(monkeypatch):
    monkeypatch.setattr(google_auth, "google_client_id", lambda: "test-client.apps.googleusercontent.com")
    with pytest.raises(google_auth.GoogleAuthError):
        google_auth.verify_credential("eyJhbGciOiJSUzI1NiJ9.eyJzdWIiOiIxIn0.c2lnbmF0dXJl")
