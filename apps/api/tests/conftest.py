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
        test_client.db_session_factory = TestingSession
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()
