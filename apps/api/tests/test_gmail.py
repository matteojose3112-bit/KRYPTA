from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse
import uuid

from cryptography.fernet import Fernet

from app.core.config import settings
from app.integrations import gmail
from app.models.gmail_connection import GmailConnection
from app.models.gmail_template import GmailTemplate


def test_gmail_status_is_unconfigured_by_default(client):
    response = client.get("/api/v1/integrations/gmail/status")
    assert response.status_code == 200
    assert response.json()["connected"] is False
    assert response.json()["configured"] is False
    assert response.json()["status"] == "not_connected"


def test_gmail_connect_requires_credentials(client):
    response = client.get("/api/v1/integrations/gmail/connect")
    assert response.status_code == 503


def test_gmail_token_encryption_round_trip(monkeypatch):
    monkeypatch.setattr(settings, "gmail_token_encryption_key", Fernet.generate_key().decode())
    encrypted = gmail._encrypt("sensitive-refresh-token")
    assert encrypted != "sensitive-refresh-token"
    assert gmail._decrypt(encrypted) == "sensitive-refresh-token"


def test_gmail_authorization_url_has_signed_state(monkeypatch):
    monkeypatch.setattr(settings, "gmail_client_id", "test-client")
    monkeypatch.setattr(settings, "gmail_redirect_uri", "https://example.test/callback")
    monkeypatch.setattr(settings, "gmail_scopes", "https://www.googleapis.com/auth/gmail.send")
    url = gmail.authorization_url(uuid.uuid4(), uuid.uuid4())
    query = parse_qs(urlparse(url).query)
    assert url.startswith("https://accounts.google.com/o/oauth2/v2/auth?")
    assert query["client_id"] == ["test-client"]
    assert query["access_type"] == ["offline"]
    assert query["state"]


def test_save_gmail_oauth_tokens_encrypts_and_scopes_connection(client, monkeypatch):
    monkeypatch.setattr(settings, "gmail_token_encryption_key", Fernet.generate_key().decode())
    monkeypatch.setattr(settings, "gmail_client_id", "client")
    monkeypatch.setattr(settings, "gmail_client_secret", "secret")
    monkeypatch.setattr(settings, "gmail_redirect_uri", "https://example.test/callback")
    monkeypatch.setattr(gmail, "_token_request", lambda data: {
        "access_token": "access-secret", "refresh_token": "refresh-secret",
        "expires_in": 3600, "scope": "https://www.googleapis.com/auth/gmail.send",
    })
    monkeypatch.setattr(gmail, "_google_userinfo", lambda token: {"email": "sender@example.com", "email_verified": True})
    db = client.db_session_factory()
    workspace_id = uuid.UUID(client.owner["active_workspace_id"])
    user_id = uuid.UUID(client.owner["user"]["id"])
    connection = gmail.save_oauth_tokens(db, workspace_id, user_id, "oauth-code")
    assert connection.email_address == "sender@example.com"
    assert connection.access_token_encrypted != "access-secret"
    assert connection.refresh_token_encrypted != "refresh-secret"
    assert gmail._decrypt(connection.refresh_token_encrypted) == "refresh-secret"
    assert connection.status == "connected"
    db.close()


def test_gmail_send_requires_connection(client):
    response = client.post("/api/v1/integrations/gmail/send", json={
        "to": "customer@example.com", "subject": "Hello", "body": "Test"
    })
    assert response.status_code == 409


def test_gmail_send_records_last_sent_at(client, monkeypatch):
    db = client.db_session_factory()
    connection = GmailConnection(
        workspace_id=uuid.UUID(client.owner["active_workspace_id"]),
        email_address="sender@example.com",
        access_token_encrypted="access",
        refresh_token_encrypted="refresh",
        expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        scopes="https://www.googleapis.com/auth/gmail.send",
        status="connected",
    )
    db.add(connection)
    db.commit()
    db.close()
    monkeypatch.setattr(gmail, "send_email", lambda db, connection, recipient, subject, body: "gmail-message-1")
    response = client.post("/api/v1/integrations/gmail/send", json={
        "to": "customer@example.com", "subject": "A follow-up", "body": "Thanks for your time."
    })
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "sent"
    assert response.json()["message_id"] == "gmail-message-1"
    db = client.db_session_factory()
    saved = db.query(GmailConnection).one()
    assert saved.last_sent_at is not None
    db.close()
    history = client.get("/api/v1/integrations/gmail/history")
    assert history.status_code == 200
    assert len(history.json()) == 1
    assert history.json()[0]["status"] == "sent"
    assert history.json()[0]["recipient"] == "customer@example.com"
    assert "body" not in history.json()[0]


def test_gmail_send_failure_returns_provider_error(client, monkeypatch):
    db = client.db_session_factory()
    db.add(GmailConnection(
        workspace_id=uuid.UUID(client.owner["active_workspace_id"]),
        email_address="sender@example.com",
        access_token_encrypted="access",
        refresh_token_encrypted="refresh",
        expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        scopes="https://www.googleapis.com/auth/gmail.send",
        status="connected",
    ))
    db.commit()
    db.close()
    monkeypatch.setattr(gmail, "send_email", lambda *args: (_ for _ in ()).throw(gmail.GmailError("provider unavailable")))
    response = client.post("/api/v1/integrations/gmail/send", json={
        "to": "customer@example.com", "subject": "Hello", "body": "Test"
    })
    assert response.status_code == 502
    assert "could not send this message" in response.json()["detail"].lower()
    history = client.get("/api/v1/integrations/gmail/history")
    assert history.status_code == 200
    assert history.json()[0]["status"] == "failed"
    assert history.json()[0]["error_message"] == "provider unavailable"



def test_gmail_templates_are_workspace_scoped_and_deduplicated(client):
    payload = {"name": "Intro", "subject": "A quick introduction", "body": "Hello there."}
    created = client.post("/api/v1/integrations/gmail/templates", json=payload)
    assert created.status_code == 201, created.text
    assert created.json()["name"] == "Intro"
    assert created.json()["body_text"] == "Hello there."
    duplicate = client.post("/api/v1/integrations/gmail/templates", json=payload)
    assert duplicate.status_code == 409
    listed = client.get("/api/v1/integrations/gmail/templates")
    assert listed.status_code == 200
    assert [item["name"] for item in listed.json()] == ["Intro"]
    deleted = client.delete("/api/v1/integrations/gmail/templates/" + created.json()["id"])
    assert deleted.status_code == 204
    assert client.get("/api/v1/integrations/gmail/templates").json() == []


def test_gmail_ambiguous_network_failure_is_not_marked_as_definite_failure(client, monkeypatch):
    db = client.db_session_factory()
    db.add(GmailConnection(
        workspace_id=uuid.UUID(client.owner["active_workspace_id"]),
        email_address="sender@example.com", access_token_encrypted="access",
        refresh_token_encrypted="refresh", expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        scopes="https://www.googleapis.com/auth/gmail.send", status="connected",
    ))
    db.commit()
    db.close()
    monkeypatch.setattr(gmail, "send_email", lambda *args: (_ for _ in ()).throw(
        gmail.GmailDeliveryUnknown("delivery status is unknown")))
    response = client.post("/api/v1/integrations/gmail/send", json={
        "to": "customer@example.com", "subject": "Hello", "body": "Test"
    })
    assert response.status_code == 502
    assert "check the gmail sent folder" in response.json()["detail"].lower()
    history = client.get("/api/v1/integrations/gmail/history")
    assert history.json()[0]["status"] == "unknown"
