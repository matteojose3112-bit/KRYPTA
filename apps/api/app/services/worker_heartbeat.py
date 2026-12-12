from datetime import datetime, timedelta, timezone
from sqlalchemy import delete

from app.models.worker_heartbeat import WorkerHeartbeat


def record_worker_heartbeat(session_factory, worker_id: str, status: str = "running") -> None:
    now = datetime.now(timezone.utc)
    with session_factory() as db:
        db.execute(delete(WorkerHeartbeat).where(
            WorkerHeartbeat.heartbeat_at < now - timedelta(days=30),
            WorkerHeartbeat.worker_id != worker_id,
        ))
        heartbeat = db.get(WorkerHeartbeat, worker_id)
        if heartbeat is None:
            heartbeat = WorkerHeartbeat(worker_id=worker_id, status=status, started_at=now, heartbeat_at=now)
            db.add(heartbeat)
        else:
            heartbeat.status = status
            heartbeat.heartbeat_at = now
        db.commit()
