import uuid
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.db.base import Base
from app.db.session import get_db
from app.main import app


@pytest.fixture()
def client():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        registered = test_client.post("/api/v1/auth/register", json={
            "email": "owner@example.com", "full_name": "Workspace Owner",
            "password": "A-Strong-Password-123", "workspace_name": "Northstar Studio"
        })
        assert registered.status_code == 201, registered.text
        auth = registered.json()
        test_client.headers.update({
            "Authorization": f"Bearer {auth['access_token']}",
            "X-Workspace-ID": auth["active_workspace_id"],
        })
        test_client.owner = auth
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def payload(**overrides):
    data = {"first_name": "Jordan", "last_name": "Mitchell", "email": "JORDAN@example.com",
            "company": "Northstar Studio", "source": "Website"}
    data.update(overrides)
    return data


def test_create_lead_normalizes_email_and_returns_record(client):
    response = client.post("/api/v1/leads", json=payload())
    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "jordan@example.com"
    assert body["status"] == "new"
    assert body["workspace_id"] == client.owner["active_workspace_id"]
    assert body["created_by_user_id"] == client.owner["user"]["id"]


def test_list_search_and_filter_leads(client):
    client.post("/api/v1/leads", json=payload())
    client.post("/api/v1/leads", json=payload(first_name="Avery", email="avery@example.com",
                                               company="Blue Sky", status="qualified"))
    assert len(client.get("/api/v1/leads").json()) == 2
    assert len(client.get("/api/v1/leads", params={"search": "northstar"}).json()) == 1
    assert len(client.get("/api/v1/leads", params={"status": "qualified"}).json()) == 1


def test_update_lead_and_assignment(client):
    created = client.post("/api/v1/leads", json=payload()).json()
    response = client.patch(f"/api/v1/leads/{created['id']}", json={"status": "contacted", "company": "New Co"})
    assert response.status_code == 200
    assert response.json()["status"] == "contacted"
    assert response.json()["company"] == "New Co"


def test_delete_lead(client):
    created = client.post("/api/v1/leads", json=payload()).json()
    assert client.delete(f"/api/v1/leads/{created['id']}").status_code == 204
    assert client.get(f"/api/v1/leads/{created['id']}").status_code == 404


def test_missing_lead_returns_404(client):
    assert client.get(f"/api/v1/leads/{uuid.uuid4()}").status_code == 404


def test_invalid_email_and_status_are_rejected(client):
    assert client.post("/api/v1/leads", json=payload(email="not-an-email")).status_code == 422
    assert client.post("/api/v1/leads", json=payload(status="won")).status_code == 422


def test_null_required_fields_are_rejected_on_update(client):
    created = client.post("/api/v1/leads", json=payload()).json()
    assert client.patch(f"/api/v1/leads/{created['id']}", json={"status": None}).status_code == 422
    assert client.patch(f"/api/v1/leads/{created['id']}", json={"first_name": None}).status_code == 422


def test_lead_activity_history(client):
    lead = client.post("/api/v1/leads", json=payload()).json()
    client.patch(f"/api/v1/leads/{lead['id']}", json={"status": "qualified"})
    history = client.get(f"/api/v1/activity/leads/{lead['id']}")
    assert history.status_code == 200
    assert [event["action"] for event in history.json()] == ["updated", "created"]


def test_leads_are_isolated_between_workspaces(client):
    lead = client.post("/api/v1/leads", json=payload()).json()
    other = client.post("/api/v1/auth/register", json={
        "email": "other@example.com", "full_name": "Other User",
        "password": "Another-Strong-123", "workspace_name": "Other Workspace"
    }).json()
    response = client.get(f"/api/v1/leads/{lead['id']}", headers={
        "Authorization": f"Bearer {other['access_token']}",
        "X-Workspace-ID": other["active_workspace_id"],
    })
    assert response.status_code == 404


def test_workspace_context_cannot_be_forged(client):
    assert client.get("/api/v1/leads", headers={"X-Workspace-ID": str(uuid.uuid4())}).status_code == 403
