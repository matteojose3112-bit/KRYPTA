import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.session import get_db

router = APIRouter(tags=["health"])
logger = logging.getLogger("krypta.health")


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
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database is not ready",
        ) from exc
    return {"status": "ready", "service": "krypta-api", "database": "ok"}
