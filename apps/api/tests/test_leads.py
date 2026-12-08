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
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def payload(**overrides):
    data = {
        "first_name": "Jordan",
        "last_name": "Mitchell",
        "email": "JORDAN@example.com",
        "company": "Northstar Studio",
        "source": "Website",
    }
    data.update(overrides)
    return data


def test_create_lead_normalizes_email_and_returns_record(client):
    response = client.post("/api/v1/leads", json=payload())
    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "jordan@example.com"
    assert body["status"] == "new"
    assert body["company"] == "Northstar Studio"
    assert body["id"]


def test_list_search_and_filter_leads(client):
    client.post("/api/v1/leads", json=payload())
    client.post("/api/v1/leads", json=payload(first_name="Avery", email="avery@example.com", company="Blue Sky", status="qualified"))
    assert len(client.get("/api/v1/leads").json()) == 2
    assert len(client.get("/api/v1/leads", params={"search": "northstar"}).json()) == 1
    qualified = client.get("/api/v1/leads", params={"status": "qualified"}).json()
    assert len(qualified) == 1
    assert qualified[0]["first_name"] == "Avery"


def test_update_lead(client):
    created = client.post("/api/v1/leads", json=payload()).json()
    response = client.patch(f"/api/v1/leads/{created['id']}", json={"status": "contacted", "company": "New Co"})
    assert response.status_code == 200
    assert response.json()["status"] == "contacted"
    assert response.json()["company"] == "New Co"


def test_delete_lead(client):
    created = client.post("/api/v1/leads", json=payload()).json()
    response = client.delete(f"/api/v1/leads/{created['id']}")
    assert response.status_code == 204
    assert client.get(f"/api/v1/leads/{created['id']}").status_code == 404


def test_missing_lead_returns_404(client):
    import uuid
    assert client.get(f"/api/v1/leads/{uuid.uuid4()}").status_code == 404


def test_invalid_email_is_rejected(client):
    response = client.post("/api/v1/leads", json=payload(email="not-an-email"))
    assert response.status_code == 422


def test_invalid_status_is_rejected(client):
    response = client.post("/api/v1/leads", json=payload(status="won"))
    assert response.status_code == 422


def test_null_required_fields_are_rejected_on_update(client):
    created = client.post("/api/v1/leads", json=payload()).json()
    response = client.patch(f"/api/v1/leads/{created['id']}", json={"status": None})
    assert response.status_code == 422
    response = client.patch(f"/api/v1/leads/{created['id']}", json={"first_name": None})
    assert response.status_code == 422
