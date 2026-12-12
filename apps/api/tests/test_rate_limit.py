from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException

from app.services.rate_limit import enforce_rate_limit
from app.models.auth_attempt import AuthAttempt


def test_rate_limit_blocks_after_configured_threshold(client):
    with client.db_session_factory() as db:
        enforce_rate_limit(db, "test-action", "workspace:user:ip", 2, timedelta(hours=1), 3600)
        enforce_rate_limit(db, "test-action", "workspace:user:ip", 2, timedelta(hours=1), 3600)
        with pytest.raises(HTTPException) as error:
            enforce_rate_limit(db, "test-action", "workspace:user:ip", 2, timedelta(hours=1), 3600)
    assert error.value.status_code == 429
    assert error.value.headers["Retry-After"] == "3600"


def test_rate_limit_buckets_are_isolated_by_identity(client):
    with client.db_session_factory() as db:
        enforce_rate_limit(db, "test-action", "workspace:user-a", 1, timedelta(hours=1), 3600)
        enforce_rate_limit(db, "test-action", "workspace:user-b", 1, timedelta(hours=1), 3600)


def test_rate_limit_prunes_old_attempt_records(client):
    old = AuthAttempt(bucket_key="a" * 64, attempted_at=datetime.now(timezone.utc) - timedelta(days=3))
    with client.db_session_factory() as db:
        db.add(old)
        db.commit()
        enforce_rate_limit(db, "retention-test", "fresh-user", 2, timedelta(hours=1), 3600)
        assert db.get(AuthAttempt, old.id) is None
