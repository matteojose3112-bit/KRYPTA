from cryptography.fernet import Fernet
from app.core.config import settings
from app.integrations import hubspot


def test_hubspot_status_is_workspace_scoped_and_unconfigured(client):
    response = client.get("/api/v1/integrations/hubspot/status")
    assert response.status_code == 200
    body = response.json()
    assert body["connected"] is False
    assert body["status"] == "not_connected"


def test_hubspot_connect_requires_app_configuration(client):
    response = client.get("/api/v1/integrations/hubspot/connect")
    assert response.status_code == 503


def test_hubspot_token_encryption_round_trip(monkeypatch):
    monkeypatch.setattr(settings, "hubspot_token_encryption_key", Fernet.generate_key().decode())
    encrypted = hubspot.encrypt_token("sensitive-refresh-token")
    assert encrypted != "sensitive-refresh-token"
    assert hubspot.decrypt_token(encrypted) == "sensitive-refresh-token"


def test_hubspot_authorization_url_contains_signed_state(monkeypatch):
    monkeypatch.setattr(settings, "hubspot_client_id", "test-client")
    monkeypatch.setattr(settings, "hubspot_redirect_uri", "https://example.test/callback")
    monkeypatch.setattr(settings, "hubspot_scopes", "crm.objects.contacts.read")
    url = hubspot.authorization_url(
        __import__("uuid").uuid4(), __import__("uuid").uuid4()
    )
    assert url.startswith("https://app.hubspot.com/oauth/authorize?")
    assert "client_id=test-client" in url
    assert "state=" in url


def test_hubspot_rejects_invalid_encryption_key(monkeypatch):
    monkeypatch.setattr(settings, "hubspot_client_id", "client")
    monkeypatch.setattr(settings, "hubspot_client_secret", "secret")
    monkeypatch.setattr(settings, "hubspot_redirect_uri", "https://example.test/callback")
    monkeypatch.setattr(settings, "hubspot_token_encryption_key", "not-a-fernet-key")
    assert hubspot.configured() is False


def test_sync_requires_a_connected_hubspot_account(client):
    response = client.post("/api/v1/integrations/hubspot/sync")
    assert response.status_code == 409
