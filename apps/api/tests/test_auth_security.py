from urllib.parse import parse_qs, urlparse


def test_refresh_rotates_cookie_and_logout_revokes_access(client):
    original_access = client.owner["access_token"]
    original_refresh = client.cookies.get("krypta_refresh")
    assert original_refresh

    refreshed = client.post("/api/v1/auth/refresh")
    assert refreshed.status_code == 200, refreshed.text
    assert refreshed.json()["access_token"] != original_access
    rotated_refresh = client.cookies.get("krypta_refresh")
    assert rotated_refresh and rotated_refresh != original_refresh

    client.cookies.set("krypta_refresh", original_refresh, path="/api/v1/auth")
    replay = client.post("/api/v1/auth/refresh")
    assert replay.status_code == 401
    client.cookies.set("krypta_refresh", rotated_refresh, path="/api/v1/auth")

    logout = client.post("/api/v1/auth/logout")
    assert logout.status_code == 204
    denied = client.get("/api/v1/auth/me")
    assert denied.status_code == 401


def test_password_reset_is_single_use_and_revokes_sessions(client, monkeypatch):
    sent = {}
    monkeypatch.setattr("app.api.auth.send_auth_email",
                        lambda recipient, subject, action_url, action_label: sent.update(url=action_url))
    response = client.post("/api/v1/auth/forgot-password", json={"email": "owner@example.com"})
    assert response.status_code == 202
    assert "token=" in sent["url"]
    token = parse_qs(urlparse(sent["url"]).query)["token"][0]

    reset = client.post("/api/v1/auth/reset-password", json={
        "token": token, "new_password": "An-Even-Stronger-Password-456"
    })
    assert reset.status_code == 200, reset.text
    assert client.get("/api/v1/auth/me").status_code == 401

    replay = client.post("/api/v1/auth/reset-password", json={
        "token": token, "new_password": "Another-Strong-Password-789"
    })
    assert replay.status_code == 400

    login = client.post("/api/v1/auth/login", json={
        "email": "owner@example.com", "password": "An-Even-Stronger-Password-456"
    })
    assert login.status_code == 200, login.text
    assert login.json()["access_token"]


def test_email_verification_token_is_single_use(client, monkeypatch):
    sent = {}
    monkeypatch.setattr("app.api.auth.send_auth_email",
                        lambda recipient, subject, action_url, action_label: sent.update(url=action_url))
    response = client.post("/api/v1/auth/resend-verification", json={"email": "owner@example.com"})
    assert response.status_code == 202
    token = parse_qs(urlparse(sent["url"]).query)["token"][0]

    verified = client.post("/api/v1/auth/verify-email", json={"token": token})
    assert verified.status_code == 200
    assert client.get("/api/v1/auth/me").json()["email_verified"] is True
    replay = client.post("/api/v1/auth/verify-email", json={"token": token})
    assert replay.status_code == 400


def test_login_rate_limit_is_shared_and_returns_retry_after(client):
    for _ in range(5):
        response = client.post("/api/v1/auth/login", json={
            "email": "owner@example.com", "password": "definitely-wrong-password"
        })
        assert response.status_code == 401
    limited = client.post("/api/v1/auth/login", json={
        "email": "owner@example.com", "password": "definitely-wrong-password"
    })
    assert limited.status_code == 429
    assert limited.headers["Retry-After"] == "900"


def test_logout_all_revokes_every_active_session(client):
    second_login = client.post("/api/v1/auth/login", json={
        "email": "owner@example.com", "password": "A-Strong-Password-123"
    })
    assert second_login.status_code == 200
    response = client.post("/api/v1/auth/logout-all")
    assert response.status_code == 204
    assert client.get("/api/v1/auth/me").status_code == 401


def test_production_verification_gate_blocks_unverified_login(client, monkeypatch):
    from app.core.config import settings

    sent = {}
    monkeypatch.setattr(settings, "require_email_verification", True)
    monkeypatch.setattr("app.api.auth.send_auth_email",
                        lambda recipient, subject, action_url, action_label: sent.update(url=action_url))

    blocked = client.post("/api/v1/auth/login", json={
        "email": "owner@example.com", "password": "A-Strong-Password-123"
    })
    assert blocked.status_code == 403
    assert "Verify your email" in blocked.json()["detail"]

    client.post("/api/v1/auth/resend-verification", json={"email": "owner@example.com"})
    token = parse_qs(urlparse(sent["url"]).query)["token"][0]
    verified = client.post("/api/v1/auth/verify-email", json={"token": token})
    assert verified.status_code == 200
    allowed = client.post("/api/v1/auth/login", json={
        "email": "owner@example.com", "password": "A-Strong-Password-123"
    })
    assert allowed.status_code == 200


def test_user_can_revoke_one_other_session(client):
    second = client.post("/api/v1/auth/login", json={
        "email": "owner@example.com", "password": "A-Strong-Password-123"
    })
    assert second.status_code == 200
    sessions = client.get("/api/v1/auth/sessions")
    assert sessions.status_code == 200
    target = next(item for item in sessions.json() if not item["current"])
    revoked = client.delete(f"/api/v1/auth/sessions/{target['id']}")
    assert revoked.status_code == 204

    second_access = second.json()["access_token"]
    denied = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {second_access}"})
    assert denied.status_code == 401
    assert client.get("/api/v1/auth/me").status_code == 200
