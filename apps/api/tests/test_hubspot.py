from sqlalchemy import select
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


def test_hubspot_sync_imports_contacts_and_deals_idempotently(client, monkeypatch):
    import uuid
    from datetime import datetime, timedelta, timezone
    from app.models.hubspot_connection import HubSpotConnection
    from app.integrations import hubspot

    db = client.db_session_factory()
    workspace_id = uuid.UUID(client.owner["active_workspace_id"])
    db.add(HubSpotConnection(
        workspace_id=workspace_id, portal_id="12345",
        access_token_encrypted="test-access", refresh_token_encrypted="test-refresh",
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=20),
        scopes="crm.objects.contacts.read crm.objects.deals.read", status="connected"
    ))
    db.commit()
    db.close()

    monkeypatch.setattr(hubspot, "get_access_token", lambda db, connection: "mock-access-token")

    seen_cursors = {"contacts": [], "deals": []}
    def fake_pages(path, token, properties, after=None, max_pages=10):
        key = "contacts" if path.endswith("/contacts") else "deals"
        seen_cursors[key].append(after)
        if key == "contacts":
            records = [{"id": "contact-1", "properties": {
                "firstname": "Morgan", "lastname": "Lee", "email": "morgan@example.com",
                "company": "Orbit Labs", "hs_lastmodifieddate": "2026-12-08T10:00:00Z"
            }}]
        else:
            records = [{"id": "deal-1", "properties": {
                "dealname": "Orbit annual contract", "amount": "18000", "dealstage": "stage-qual",
                "deal_currency_code": "USD", "closedate": None, "hs_lastmodifieddate": "2026-12-08T10:00:00Z"
            }}]
        return records, f"next-{key}" if after is None else None

    monkeypatch.setattr(hubspot, "_pages", fake_pages)
    monkeypatch.setattr(hubspot, "_hubspot_get", lambda path, token, params=None: {
        "results": [{"stages": [{"id": "stage-qual", "label": "Qualification",
                                 "metadata": {"probability": "0.1", "isClosed": False}}]}]
    })

    from app.services.job_queue import process_next_job
    first = client.post("/api/v1/integrations/hubspot/sync")
    assert first.status_code == 202, first.text
    assert first.json()["status"] == "queued"
    assert process_next_job(client.db_session_factory) is True
    second = client.post("/api/v1/integrations/hubspot/sync")
    assert second.status_code == 202
    assert process_next_job(client.db_session_factory) is True
    assert len(client.get("/api/v1/leads").json()) == 1
    assert len(client.get("/api/v1/deals").json()) == 1
    runs = client.get("/api/v1/integrations/hubspot/sync-runs").json()
    assert len(runs) == 2
    assert all(run["status"] == "success" for run in runs)
    assert seen_cursors == {"contacts": [None, "next-contacts"], "deals": [None, "next-deals"]}



def test_hubspot_sync_dispatch_is_idempotent_while_active(client):
    import uuid
    from datetime import datetime, timedelta, timezone
    from app.models.hubspot_connection import HubSpotConnection
    from app.models.background_job import BackgroundJob

    workspace_id = uuid.UUID(client.owner["active_workspace_id"])
    with client.db_session_factory() as db:
        db.add(HubSpotConnection(
            workspace_id=workspace_id, portal_id="12345",
            access_token_encrypted="test-access", refresh_token_encrypted="test-refresh",
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=20),
            scopes="crm.objects.contacts.read crm.objects.deals.read", status="connected"
        ))
        db.commit()
    first = client.post("/api/v1/integrations/hubspot/sync")
    second = client.post("/api/v1/integrations/hubspot/sync")
    assert first.status_code == second.status_code == 202
    assert first.json()["id"] == second.json()["id"]
    with client.db_session_factory() as db:
        jobs = db.query(BackgroundJob).filter(BackgroundJob.job_type == "hubspot.sync").all()
        assert len(jobs) == 1
        assert jobs[0].status == "pending"



def test_hubspot_sync_failure_is_dead_lettered_and_owner_can_retry(client, monkeypatch):
    import uuid
    from datetime import datetime, timedelta, timezone
    from app.models.hubspot_connection import HubSpotConnection
    from app.models.background_job import BackgroundJob
    from app.integrations import hubspot
    from app.services.job_queue import process_next_job

    workspace_id = uuid.UUID(client.owner["active_workspace_id"])
    with client.db_session_factory() as db:
        db.add(HubSpotConnection(
            workspace_id=workspace_id, portal_id="12345",
            access_token_encrypted="test-access", refresh_token_encrypted="test-refresh",
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=20),
            scopes="crm.objects.contacts.read crm.objects.deals.read", status="connected"
        ))
        db.commit()

    monkeypatch.setattr(hubspot, "sync_workspace", lambda *args, **kwargs: (_ for _ in ()).throw(
        hubspot.HubSpotError("temporary provider failure")))
    queued = client.post("/api/v1/integrations/hubspot/sync")
    assert queued.status_code == 202
    run_id = queued.json()["id"]

    with client.db_session_factory() as db:
        job = db.query(BackgroundJob).filter(BackgroundJob.job_type == "hubspot.sync").one()
        job.max_attempts = 1
        db.commit()

    assert process_next_job(client.db_session_factory) is True
    history = client.get("/api/v1/integrations/hubspot/sync-runs").json()
    assert history[0]["id"] == run_id
    assert history[0]["status"] == "failed"
    assert "temporary provider failure" in history[0]["error_message"]

    retry = client.post(f"/api/v1/integrations/hubspot/sync-runs/{run_id}/retry")
    assert retry.status_code == 202, retry.text
    assert retry.json()["status"] == "queued"
    with client.db_session_factory() as db:
        jobs = db.query(BackgroundJob).filter(BackgroundJob.job_type == "hubspot.sync").all()
        assert len(jobs) == 2
        assert sum(job.status == "pending" for job in jobs) == 1


def test_hubspot_field_ownership_updates_remote_owned_fields_and_preserves_local_edits():
    from types import SimpleNamespace
    from app.integrations.hubspot import _apply_synced_properties

    entity = SimpleNamespace(first_name="Morgan", last_name="Lee", company="Locally Chosen Co")
    mapping = SimpleNamespace(synced_properties={
        "first_name": "Morgan", "last_name": "Lee"
    })

    _apply_synced_properties(entity, mapping, {
        "first_name": "Morgana", "last_name": "Lee", "company": "HubSpot Company"
    })

    assert entity.first_name == "Morgana"  # unchanged locally, so HubSpot still owns it
    assert entity.last_name == "Lee"
    assert entity.company == "Locally Chosen Co"  # no snapshot: existing local value wins
    assert mapping.synced_properties == {"first_name": "Morgana", "last_name": "Lee", "company": {"_owner": "local"}}


def test_hubspot_field_ownership_fills_blanks_then_yields_to_local_changes():
    from types import SimpleNamespace
    from app.integrations.hubspot import _apply_synced_properties

    entity = SimpleNamespace(first_name="", company=None)
    mapping = SimpleNamespace(synced_properties=None)

    _apply_synced_properties(entity, mapping, {
        "first_name": "Morgan", "company": "Orbit Labs"
    })
    assert entity.first_name == "Morgan"
    assert entity.company == "Orbit Labs"
    assert mapping.synced_properties == {"first_name": "Morgan", "company": "Orbit Labs"}

    entity.first_name = "Morgan Local"
    _apply_synced_properties(entity, mapping, {
        "first_name": "Morgan Remote", "company": "Orbit Systems"
    })
    assert entity.first_name == "Morgan Local"
    assert entity.company == "Orbit Systems"
    assert mapping.synced_properties == {"first_name": {"_owner": "local"}, "company": "Orbit Systems"}

    entity.company = None  # an intentional local clear must not be repopulated
    _apply_synced_properties(entity, mapping, {
        "first_name": "Morgan Remote 2", "company": "Orbit Labs 2"
    })
    assert entity.first_name == "Morgan Local"
    assert entity.company is None
    assert mapping.synced_properties == {"first_name": {"_owner": "local"}, "company": {"_owner": "local"}}


def test_hubspot_contact_mapping_cannot_mutate_another_workspaces_lead(client, monkeypatch):
    import uuid
    from app.models.lead import Lead
    from app.models.hubspot_connection import HubSpotObjectMap
    from app.integrations import hubspot

    foreign = client.post("/api/v1/auth/register", json={
        "email": "foreign-owner@example.com", "full_name": "Foreign Owner",
        "password": "Foreign-Password-123", "workspace_name": "Foreign Workspace"
    })
    assert foreign.status_code == 201
    foreign_auth = foreign.json()
    foreign_headers = {
        "Authorization": f"Bearer {foreign_auth['access_token']}",
        "X-Workspace-ID": foreign_auth["active_workspace_id"],
    }
    created = client.post("/api/v1/leads", headers=foreign_headers, json={
        "first_name": "Private", "last_name": "Lead",
        "email": "shared@example.com", "company": "Foreign Company"
    })
    assert created.status_code == 201, created.text
    foreign_lead_id = uuid.UUID(created.json()["id"])

    workspace_id = uuid.UUID(client.owner["active_workspace_id"])
    actor_id = uuid.UUID(client.owner["user"]["id"])
    with client.db_session_factory() as db:
        db.add(HubSpotObjectMap(
            workspace_id=workspace_id, object_type="contact",
            remote_id="remote-contact-foreign-map", local_id=foreign_lead_id,
        ))
        db.commit()

    monkeypatch.setattr(hubspot, "_pages", lambda *args, **kwargs: ([{
        "id": "remote-contact-foreign-map",
        "properties": {
            "firstname": "Remote", "lastname": "Contact",
            "email": "shared@example.com", "company": "HubSpot Company",
        },
    }], None))

    with client.db_session_factory() as db:
        imported, skipped, cursor = hubspot._upsert_contacts(
            db, workspace_id, actor_id, "mock-token", None
        )
        db.commit()
        assert (imported, skipped, cursor) == (1, 0, None)

    with client.db_session_factory() as db:
        foreign_lead = db.get(Lead, foreign_lead_id)
        assert foreign_lead.first_name == "Private"
        assert foreign_lead.company == "Foreign Company"
        local_lead = db.scalar(select(Lead).where(
            Lead.workspace_id == workspace_id, Lead.email == "shared@example.com"
        ))
        assert local_lead is not None
        assert local_lead.first_name == "Remote"



def test_hubspot_deal_mapping_cannot_mutate_another_workspaces_deal(client, monkeypatch):
    import uuid
    from app.models.deal import Deal
    from app.models.hubspot_connection import HubSpotObjectMap
    from app.integrations import hubspot

    foreign = client.post("/api/v1/auth/register", json={
        "email": "foreign-deal-owner@example.com", "full_name": "Foreign Deal Owner",
        "password": "Foreign-Deal-Password-123", "workspace_name": "Foreign Deal Workspace"
    })
    assert foreign.status_code == 201
    foreign_auth = foreign.json()
    foreign_headers = {
        "Authorization": f"Bearer {foreign_auth['access_token']}",
        "X-Workspace-ID": foreign_auth["active_workspace_id"],
    }
    foreign_stages = client.get("/api/v1/pipeline/stages", headers=foreign_headers)
    assert foreign_stages.status_code == 200
    foreign_deal_response = client.post("/api/v1/deals", headers=foreign_headers, json={
        "title": "Foreign private opportunity", "amount": "7000.00", "currency": "USD",
        "stage_id": foreign_stages.json()[0]["id"],
    })
    assert foreign_deal_response.status_code == 201, foreign_deal_response.text
    foreign_deal_id = uuid.UUID(foreign_deal_response.json()["id"])

    workspace_id = uuid.UUID(client.owner["active_workspace_id"])
    actor_id = uuid.UUID(client.owner["user"]["id"])
    with client.db_session_factory() as db:
        db.add(HubSpotObjectMap(
            workspace_id=workspace_id, object_type="deal",
            remote_id="remote-deal-foreign-map", local_id=foreign_deal_id,
        ))
        db.commit()

    monkeypatch.setattr(hubspot, "_pages", lambda *args, **kwargs: ([{
        "id": "remote-deal-foreign-map",
        "properties": {
            "dealname": "Imported local opportunity", "amount": "12000",
            "dealstage": "stage-qual", "deal_currency_code": "USD",
            "closedate": None, "hs_lastmodifieddate": "2026-12-10T10:00:00Z",
        },
    }], None))
    monkeypatch.setattr(hubspot, "_hubspot_get", lambda *args, **kwargs: {
        "results": [{"stages": [{
            "id": "stage-qual", "label": "Qualification",
            "metadata": {"probability": "0.1", "isClosed": False},
        }]}]
    })

    with client.db_session_factory() as db:
        imported, skipped, cursor = hubspot._upsert_deals(
            db, workspace_id, actor_id, "mock-token", None
        )
        db.commit()
        assert (imported, skipped, cursor) == (1, 0, None)

    with client.db_session_factory() as db:
        foreign_deal = db.get(Deal, foreign_deal_id)
        assert foreign_deal.title == "Foreign private opportunity"
        assert str(foreign_deal.amount) == "7000.00"
        local_deal = db.scalar(select(Deal).where(
            Deal.workspace_id == workspace_id, Deal.title == "Imported local opportunity"
        ))
        assert local_deal is not None
        assert str(local_deal.amount) == "12000.00"
