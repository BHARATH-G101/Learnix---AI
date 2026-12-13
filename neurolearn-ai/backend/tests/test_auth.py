def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_register_validation(client, admin):
    r = client.post("/api/auth/register", json={"email": "bad", "full_name": "X", "password": "short"})
    assert r.status_code == 422
    r = client.post("/api/auth/register", json={"email": "x@example.com", "full_name": "Xavier", "password": "lettersonly"})
    assert r.status_code == 422 and "number" in r.json()["detail"]


def test_duplicate_email(client, admin):
    r = client.post("/api/auth/register", json={"email": "ADMIN@example.com", "full_name": "Dup", "password": "Passw0rd!x"})
    assert r.status_code == 409


def test_login_and_me(client, admin):
    r = client.post("/api/auth/login", json={"email": "admin@example.com", "password": "wrong-pass1"})
    assert r.status_code == 401
    r = client.post("/api/auth/login", json={"email": "admin@example.com", "password": "Passw0rd!x"})
    assert r.status_code == 200
    token = r.json()["access_token"]
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200 and me.json()["email"] == "admin@example.com"


def test_protected_endpoints_require_token(client):
    for path in ("/api/dashboard", "/api/knowledge", "/api/ml/models", "/api/chat/conversations"):
        assert client.get(path).status_code == 401
    assert client.get("/api/dashboard", headers={"Authorization": "Bearer not-a-token"}).status_code == 401


def test_rbac(client, viewer, analyst):
    # viewers cannot add knowledge or train models
    r = client.post("/api/acquisition/text", json={"title": "Nope", "content": "Viewers cannot add knowledge."},
                    headers=viewer)
    assert r.status_code == 403
    # only admins see users and audit logs
    assert client.get("/api/users", headers=analyst).status_code == 403
    assert client.get("/api/audit", headers=analyst).status_code == 403


def test_audit_log_records_actions(client, admin):
    r = client.get("/api/audit", headers=admin)
    assert r.status_code == 200
    actions = {i["action"] for i in r.json()["items"]}
    assert {"user.register", "user.login", "user.login_failed"} <= actions


def test_admin_sets_email_and_password(client, admin):
    r = client.post("/api/auth/register", json={"email": "staff@example.com", "full_name": "Staff Member", "password": "Passw0rd!x"})
    uid, staff = r.json()["user"]["id"], {"Authorization": f"Bearer {r.json()['access_token']}"}
    # Admin changes email and password with no current password.
    r = client.patch(f"/api/users/{uid}", json={"email": "Staff.New@Example.com", "password": "Reset12345"}, headers=admin)
    assert r.status_code == 200 and r.json()["email"] == "staff.new@example.com"
    assert client.post("/api/auth/login", json={"email": "staff.new@example.com", "password": "Reset12345"}).status_code == 200
    assert client.post("/api/auth/login", json={"email": "staff@example.com", "password": "Passw0rd!x"}).status_code == 401
    # Admin can change their own sign-in details the same way.
    me = client.get("/api/auth/me", headers=admin).json()
    assert client.patch(f"/api/users/{me['id']}", json={"password": "AdminNew123"}, headers=admin).status_code == 200
    r = client.post("/api/auth/login", json={"email": me["email"], "password": "AdminNew123"})
    assert r.status_code == 200
    # Resetting your own password signs out your other sessions; continue with the fresh login.
    admin.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    # Validation: taken email, weak password.
    assert client.patch(f"/api/users/{uid}", json={"email": me["email"]}, headers=admin).status_code == 409
    assert client.patch(f"/api/users/{uid}", json={"password": "short"}, headers=admin).status_code == 422
    # Audit records the reset but never the password itself.
    items = client.get("/api/audit", headers=admin).json()["items"]
    resets = [a for a in items if a["action"] == "user.admin_update" and (a["details"] or {}).get("password_reset")]
    assert resets and all("Reset12345" not in str(a["details"]) and "AdminNew123" not in str(a["details"]) for a in items)


def test_only_admin_can_change_credentials(client, admin):
    r = client.post("/api/auth/register", json={"email": "self@example.com", "full_name": "Self Service", "password": "Passw0rd!x"})
    uid, h = r.json()["user"]["id"], {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.patch(f"/api/users/{uid}", json={"password": "Mine123456"}, headers=h).status_code == 403
    assert client.post("/api/auth/change-password", json={"current_password": "Passw0rd!x", "new_password": "Mine123456"},
                       headers=h).status_code in (404, 405)
    # Profile update changes the name only; an email in the body is ignored.
    r = client.patch("/api/auth/me", json={"full_name": "Renamed", "email": "hijack@example.com"}, headers=h)
    assert r.status_code == 200 and r.json()["full_name"] == "Renamed" and r.json()["email"] == "self@example.com"


def test_admin_role_changes_and_delete(client, admin):
    me = client.get("/api/auth/me", headers=admin).json()
    # The only admin can't demote, disable or delete themselves.
    assert client.patch(f"/api/users/{me['id']}", json={"role": "analyst"}, headers=admin).status_code == 400
    assert client.patch(f"/api/users/{me['id']}", json={"is_active": False}, headers=admin).status_code == 400
    assert client.delete(f"/api/users/{me['id']}", headers=admin).status_code == 400
    # Promote someone else, then the original admin may step down.
    r = client.post("/api/auth/register", json={"email": "second@example.com", "full_name": "Second Admin", "password": "Passw0rd!x"})
    second_id, second = r.json()["user"]["id"], {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.patch(f"/api/users/{second_id}", json={"role": "admin"}, headers=admin).json()["role"] == "admin"
    assert client.patch(f"/api/users/{me['id']}", json={"role": "analyst"}, headers=admin).json()["role"] == "analyst"
    # The new admin deletes an account with a private conversation; the account and its chats are gone.
    r = client.post("/api/auth/register", json={"email": "leaver@example.com", "full_name": "Leaver", "password": "Passw0rd!x"})
    leaver_id, leaver = r.json()["user"]["id"], {"Authorization": f"Bearer {r.json()['access_token']}"}
    conv = client.post("/api/chat/conversations", headers=leaver).json()
    assert client.delete(f"/api/users/{leaver_id}", headers=admin).status_code == 403  # no longer admin
    assert client.delete(f"/api/users/{leaver_id}", headers=second).status_code == 204
    assert client.post("/api/auth/login", json={"email": "leaver@example.com", "password": "Passw0rd!x"}).status_code == 401
    assert all(u["id"] != leaver_id for u in client.get("/api/users", headers=second).json())
    assert client.get(f"/api/chat/conversations/{conv['id']}", headers=second).status_code == 404
    assert any(a["action"] == "user.delete" for a in client.get("/api/audit", headers=second).json()["items"])
    # Restore the shared admin fixture for later tests.
    assert client.patch(f"/api/users/{me['id']}", json={"role": "admin"}, headers=second).json()["role"] == "admin"


def _hdr(r):
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_deleted_account_token_cannot_open_new_account_with_reused_id(client, admin):
    r = client.post("/api/auth/register", json={"email": "gone@example.com", "full_name": "Gone User", "password": "Passw0rd!x"})
    old_id, old_token = r.json()["user"]["id"], _hdr(r)
    assert client.delete(f"/api/users/{old_id}", headers=admin).status_code == 204
    r = client.post("/api/auth/register", json={"email": "newcomer@example.com", "full_name": "New Comer", "password": "Passw0rd!x"})
    assert r.status_code == 201
    # Whether or not the database reused the id, the deleted person's token must not work.
    assert client.get("/api/auth/me", headers=old_token).status_code == 401
    assert client.get("/api/auth/me", headers=_hdr(r)).json()["email"] == "newcomer@example.com"


def test_password_reset_and_disable_end_existing_sessions(client, admin):
    import time
    r = client.post("/api/auth/register", json={"email": "session@example.com", "full_name": "Sess Ion", "password": "Passw0rd!x"})
    uid, token = r.json()["user"]["id"], _hdr(r)
    time.sleep(1.1)  # tokens carry whole-second issue times
    assert client.patch(f"/api/users/{uid}", json={"password": "Changed123"}, headers=admin).status_code == 200
    assert client.get("/api/auth/me", headers=token).status_code == 401
    time.sleep(1.1)
    fresh = _hdr(client.post("/api/auth/login", json={"email": "session@example.com", "password": "Changed123"}))
    assert client.get("/api/auth/me", headers=fresh).status_code == 200
    time.sleep(1.1)
    client.patch(f"/api/users/{uid}", json={"is_active": False}, headers=admin)
    client.patch(f"/api/users/{uid}", json={"is_active": True}, headers=admin)
    assert client.get("/api/auth/me", headers=fresh).status_code == 401  # re-enabling does not revive old sessions


def test_rate_limit_ignores_spoofed_forwarded_for(client, monkeypatch):
    from app.core import rate_limit
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "rate_limit_auth_per_minute", 3)
    rate_limit.limiter.reset()
    codes = [client.post("/api/auth/login", json={"email": "x@example.com", "password": "nope"},
                         headers={"X-Forwarded-For": f"10.0.0.{i}"}).status_code for i in range(6)]
    rate_limit.limiter.reset()
    assert 429 in codes, codes


def test_csv_reports_neutralise_formulas():
    from app.engines.reports import build_csv
    out = build_csv(["title", "n"], [["=HYPERLINK(\"http://x\")", -5], ["+cmd", 3.2], ["normal", None]]).decode("utf-8-sig")
    assert "'=HYPERLINK" in out and "'+cmd" in out and ",-5" in out and "normal," in out
