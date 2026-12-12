from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_endpoint_returns_ok() -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "krypta-api"}


def test_root_endpoint_identifies_service() -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["name"] == "KRYPTA"


from sqlalchemy.exc import SQLAlchemyError

from app.db.session import get_db


def test_readiness_check_confirms_database_connection() -> None:
    response = client.get("/api/v1/ready")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "service": "krypta-api",
        "database": "ok",
    }


def test_readiness_check_returns_503_when_database_is_unavailable() -> None:
    def unavailable_db():
        class BrokenSession:
            def execute(self, statement):
                raise SQLAlchemyError("database unavailable")

        yield BrokenSession()

    app.dependency_overrides[get_db] = unavailable_db
    try:
        response = client.get("/api/v1/ready")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 503
    assert response.json()["detail"] == "Database is not ready"
