def test_password_recovery_requests_are_rate_limited(client):
    for _ in range(3):
        response = client.post("/api/v1/auth/forgot-password", json={"email": "owner@example.com"})
        assert response.status_code == 202
    limited = client.post("/api/v1/auth/forgot-password", json={"email": "owner@example.com"})
    assert limited.status_code == 429
    assert limited.headers["Retry-After"] == "3600"


def test_refresh_rejects_untrusted_browser_origin(client):
    response = client.post("/api/v1/auth/refresh", headers={"Origin": "https://attacker.invalid"})
    assert response.status_code == 403
