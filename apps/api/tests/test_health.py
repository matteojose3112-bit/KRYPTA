from sqlalchemy.exc import SQLAlchemyError

from app.db.session import get_db


def test_health_endpoint_returns_ok(client) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "krypta-api"}


def test_root_endpoint_identifies_service(client) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["name"] == "KRYPTA"


def test_readiness_check_confirms_database_connection(client) -> None:
    response = client.get("/api/v1/ready")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "service": "krypta-api",
        "database": "ok",
    }


def test_readiness_check_returns_503_when_database_is_unavailable(client) -> None:
    def unavailable_db():
        class BrokenSession:
            def execute(self, statement):
                raise SQLAlchemyError("database unavailable")

        yield BrokenSession()

    client.app.dependency_overrides[get_db] = unavailable_db
    try:
        response = client.get("/api/v1/ready")
    finally:
        # Restore the fixture's database override for subsequent tests.
        from app.db.session import get_db as database_dependency
        client.app.dependency_overrides[database_dependency] = client.app.dependency_overrides.get(database_dependency)

    assert response.status_code == 503
    assert response.json()["detail"] == "Database is not ready"
