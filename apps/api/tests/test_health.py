from datetime import datetime, timedelta, timezone

from sqlalchemy.exc import SQLAlchemyError

from app.db.session import get_db
from app.models.worker_heartbeat import WorkerHeartbeat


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
    assert response.json() == {"status": "ready", "service": "krypta-api", "database": "ok"}


def test_readiness_check_returns_503_when_database_is_unavailable(client) -> None:
    def unavailable_db():
        class BrokenSession:
            def execute(self, statement):
                raise SQLAlchemyError("database unavailable")
        yield BrokenSession()

    original_override = client.app.dependency_overrides[get_db]
    client.app.dependency_overrides[get_db] = unavailable_db
    try:
        response = client.get("/api/v1/ready")
    finally:
        client.app.dependency_overrides[get_db] = original_override
    assert response.status_code == 503
    assert response.json()["detail"] == "Database is not ready"


def test_worker_health_reports_recent_heartbeat(client) -> None:
    with client.db_session_factory() as db:
        db.add(WorkerHeartbeat(worker_id="test-worker", status="running",
                               heartbeat_at=datetime.now(timezone.utc)))
        db.commit()
    response = client.get("/api/v1/health/worker")
    assert response.status_code == 200
    assert response.json()["active_workers"] == 1


def test_worker_health_returns_503_without_recent_heartbeat(client) -> None:
    with client.db_session_factory() as db:
        db.add(WorkerHeartbeat(worker_id="stale-worker", status="running",
                               heartbeat_at=datetime.now(timezone.utc) - timedelta(minutes=5)))
        db.commit()
    response = client.get("/api/v1/health/worker")
    assert response.status_code == 503
    assert response.json()["detail"] == "No active background worker heartbeat"


def test_worker_health_returns_503_when_database_is_unavailable(client) -> None:
    def unavailable_db():
        class BrokenSession:
            def scalar(self, statement):
                raise SQLAlchemyError("database unavailable")
        yield BrokenSession()

    original_override = client.app.dependency_overrides[get_db]
    client.app.dependency_overrides[get_db] = unavailable_db
    try:
        response = client.get("/api/v1/health/worker")
    finally:
        client.app.dependency_overrides[get_db] = original_override
    assert response.status_code == 503
    assert response.json()["detail"] == "Worker health is unavailable because the database is not ready"


def test_unknown_api_route_returns_404_instead_of_spa_fallback(client) -> None:
    response = client.get("/api/v1/route-that-does-not-exist")
    assert response.status_code == 404
    assert response.json() == {"detail": "Not Found"}
