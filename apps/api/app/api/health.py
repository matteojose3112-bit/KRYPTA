import logging
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.worker_heartbeat import WorkerHeartbeat

router = APIRouter(tags=["health"])
logger = logging.getLogger("krypta.health")
WORKER_HEARTBEAT_MAX_AGE = timedelta(seconds=60)


@router.get("/health", summary="Liveness check")
async def health_check() -> dict[str, str]:
    """Confirm that the API process is running."""
    return {"status": "ok", "service": "krypta-api"}


@router.get("/ready", summary="Readiness check")
def readiness_check(db: Session = Depends(get_db)) -> dict[str, str]:
    """Confirm that the API can reach its configured database."""
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        logger.warning("readiness.database_unavailable", extra={"event": "readiness.database_unavailable"})
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Database is not ready") from exc
    return {"status": "ready", "service": "krypta-api", "database": "ok"}


@router.get("/health/worker", summary="Background worker liveness")
def worker_health(db: Session = Depends(get_db)) -> dict[str, int | str]:
    """Report whether at least one worker has checked in recently."""
    cutoff = datetime.now(timezone.utc) - WORKER_HEARTBEAT_MAX_AGE
    try:
        count = db.scalar(select(func.count(WorkerHeartbeat.worker_id)).where(
            WorkerHeartbeat.status == "running", WorkerHeartbeat.heartbeat_at >= cutoff
        )) or 0
    except SQLAlchemyError as exc:
        logger.warning("worker.health.database_unavailable", extra={"event": "worker.health.database_unavailable"})
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Worker health is unavailable because the database is not ready",
        ) from exc
    if count == 0:
        logger.warning("worker.health.degraded", extra={"event": "worker.health.degraded"})
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            detail="No active background worker heartbeat")
    return {"status": "ok", "service": "krypta-worker", "active_workers": count}
