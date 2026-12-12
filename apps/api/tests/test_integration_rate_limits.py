from datetime import datetime, timedelta, timezone
import uuid

from app.integrations import gmail
from app.models.gmail_connection import GmailConnection
from app.models.hubspot_connection import HubSpotConnection


def test_hubspot_sync_endpoint_is_rate_limited(client):
    workspace_id = uuid.UUID(client.owner["active_workspace_id"])
    with client.db_session_factory() as db:
        db.add(HubSpotConnection(
            workspace_id=workspace_id, portal_id="12345",
            access_token_encrypted="access", refresh_token_encrypted="refresh",
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
            scopes="crm.objects.contacts.read crm.objects.deals.read", status="connected",
        ))
        db.commit()

    for _ in range(6):
        response = client.post("/api/v1/integrations/hubspot/sync")
        assert response.status_code == 202, response.text

    limited = client.post("/api/v1/integrations/hubspot/sync")
    assert limited.status_code == 429
    assert limited.headers["Retry-After"] == "3600"


def test_gmail_manual_send_endpoint_is_rate_limited(client, monkeypatch):
    workspace_id = uuid.UUID(client.owner["active_workspace_id"])
    with client.db_session_factory() as db:
        db.add(GmailConnection(
            workspace_id=workspace_id, email_address="sender@example.com",
            access_token_encrypted="access", refresh_token_encrypted="refresh",
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
            scopes="https://www.googleapis.com/auth/gmail.send", status="connected",
        ))
        db.commit()

    monkeypatch.setattr(gmail, "send_email", lambda *args: "provider-message-id")
    payload = {"to": "customer@example.com", "subject": "Hello", "body": "Test"}
    for _ in range(30):
        response = client.post("/api/v1/integrations/gmail/send", json=payload)
        assert response.status_code == 200, response.text

    limited = client.post("/api/v1/integrations/gmail/send", json=payload)
    assert limited.status_code == 429
    assert limited.headers["Retry-After"] == "3600"
