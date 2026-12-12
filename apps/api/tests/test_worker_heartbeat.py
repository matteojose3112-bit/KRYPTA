from datetime import datetime, timedelta, timezone

from app.models.worker_heartbeat import WorkerHeartbeat
from app.services.worker_heartbeat import record_worker_heartbeat


def test_worker_heartbeat_updates_status_and_timestamp(client):
    worker_id = "heartbeat-test-worker"
    record_worker_heartbeat(client.db_session_factory, worker_id, "running")
    with client.db_session_factory() as db:
        first = db.get(WorkerHeartbeat, worker_id)
        assert first is not None and first.status == "running"
        first_timestamp = first.heartbeat_at

    record_worker_heartbeat(client.db_session_factory, worker_id, "stopped")
    with client.db_session_factory() as db:
        updated = db.get(WorkerHeartbeat, worker_id)
        assert updated.status == "stopped"
        assert updated.heartbeat_at >= first_timestamp


def test_worker_heartbeat_prunes_records_older_than_thirty_days(client):
    with client.db_session_factory() as db:
        db.add(WorkerHeartbeat(
            worker_id="very-old-worker",
            status="stopped",
            heartbeat_at=datetime.now(timezone.utc) - timedelta(days=31),
        ))
        db.commit()

    record_worker_heartbeat(client.db_session_factory, "current-worker", "running")
    with client.db_session_factory() as db:
        assert db.get(WorkerHeartbeat, "very-old-worker") is None
        assert db.get(WorkerHeartbeat, "current-worker").status == "running"
