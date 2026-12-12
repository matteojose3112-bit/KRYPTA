import hashlib
import hmac
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.auth_attempt import AuthAttempt


def enforce_rate_limit(
    db: Session,
    action: str,
    identity: str,
    limit: int,
    window: timedelta,
    retry_after_seconds: int,
) -> None:
    """Apply a shared database-backed fixed-window limit without storing raw identities."""
    bucket = hmac.new(
        settings.jwt_secret.encode(),
        f"rate:{action}:{identity}".encode(),
        hashlib.sha256,
    ).hexdigest()
    now = datetime.now(timezone.utc)
    db.execute(delete(AuthAttempt).where(AuthAttempt.attempted_at < now - timedelta(days=2)))
    count = db.scalar(select(func.count(AuthAttempt.id)).where(
        AuthAttempt.bucket_key == bucket,
        AuthAttempt.attempted_at >= now - window,
    )) or 0
    if count >= limit:
        raise HTTPException(
            status_code=429,
            detail="Too many requests. Please try again later.",
            headers={"Retry-After": str(retry_after_seconds)},
        )
    db.add(AuthAttempt(bucket_key=bucket, attempted_at=now))
    db.commit()
