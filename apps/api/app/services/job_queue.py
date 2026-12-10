import hashlib
import uuid
from datetime import datetime, timedelta, timezone
from sqlalchemy import or_, select
from sqlalchemy.orm import Session
from app.models.background_job import BackgroundJob
from app.models.automation import AutomationRun
from app.models.hubspot_connection import HubSpotConnection, IntegrationSyncRun


MAX_ATTEMPTS = 5
LOCK_TIMEOUT = timedelta(minutes=5)


def enqueue_job(db: Session, workspace_id: uuid.UUID, job_type: str, payload: dict, idempotency_key: str) -> BackgroundJob:
    existing = db.scalar(select(BackgroundJob).where(
        BackgroundJob.workspace_id == workspace_id,
        BackgroundJob.idempotency_key == idempotency_key))
    if existing:
        return existing
    job = BackgroundJob(workspace_id=workspace_id, job_type=job_type, payload=payload,
                        idempotency_key=idempotency_key, max_attempts=MAX_ATTEMPTS)
    db.add(job)
    db.flush()
    return job


def process_next_job(session_factory) -> bool:
    now = datetime.now(timezone.utc)
    with session_factory() as db:
        job = db.scalar(select(BackgroundJob).where(
            or_(
                (BackgroundJob.status == "pending") & (BackgroundJob.available_at <= now),
                (BackgroundJob.status == "running") & (BackgroundJob.locked_at <= now - LOCK_TIMEOUT),
            )
        ).order_by(BackgroundJob.available_at, BackgroundJob.created_at).with_for_update(skip_locked=True).limit(1))
        if job is None:
            return False
        job.status, job.locked_at = "running", now
        job.attempts += 1
        job_id, job_type, payload, workspace_id = job.id, job.job_type, dict(job.payload), job.workspace_id
        db.commit()

    error = None
    try:
        if job_type == "automation.run":
            from app.services.automation_engine import execute_queued_run
            with session_factory() as db:
                execute_queued_run(db, workspace_id, uuid.UUID(payload["run_id"]))
                db.commit()
        elif job_type == "hubspot.sync":
            from app.integrations import hubspot
            with session_factory() as db:
                run = db.scalar(select(IntegrationSyncRun).where(
                    IntegrationSyncRun.id == uuid.UUID(payload["run_id"]),
                    IntegrationSyncRun.workspace_id == workspace_id,
                    IntegrationSyncRun.provider == "hubspot").with_for_update())
                if run is None:
                    raise ValueError("HubSpot sync run no longer exists in this workspace")
                if run.status != "success":
                    connection = db.scalar(select(HubSpotConnection).where(
                        HubSpotConnection.workspace_id == workspace_id))
                    if connection is None or connection.status != "connected":
                        raise ValueError("HubSpot connection is unavailable; reconnect before retrying")
                    run.status = "running"
                    run.current_object = "contacts"
                    db.commit()

                    def record_progress(object_type, imported, skipped):
                        current = db.get(IntegrationSyncRun, uuid.UUID(payload["run_id"]))
                        if object_type == "contacts":
                            current.contacts_imported += imported
                            current.current_object = "deals"
                        else:
                            current.deals_imported += imported
                            current.current_object = None
                        current.imported_count = current.contacts_imported + current.deals_imported
                        current.skipped_count += skipped

                    result = hubspot.sync_workspace(
                        db, connection, workspace_id, uuid.UUID(payload["actor_id"]),
                        progress_callback=record_progress)
                    run = db.get(IntegrationSyncRun, uuid.UUID(payload["run_id"]))
                    run.status = "success"
                    run.imported_count = run.contacts_imported + run.deals_imported
                    run.error_message = None
                    run.current_object = None
                    run.completed_at = datetime.now(timezone.utc)
                    db.commit()
        else:
            raise ValueError(f"Unsupported background job type: {job_type}")
    except Exception as exc:
        error = str(exc)[:2000]

    with session_factory() as db:
        job = db.scalar(select(BackgroundJob).where(BackgroundJob.id == job_id).with_for_update())
        if job is None:
            return True
        job.locked_at = None
        if error is None:
            job.status, job.completed_at, job.last_error = "succeeded", datetime.now(timezone.utc), None
        elif job.attempts >= job.max_attempts:
            job.status, job.last_error = "dead", error
            run_id = payload.get("run_id")
            if job_type == "automation.run" and run_id:
                run = db.get(AutomationRun, uuid.UUID(run_id))
                if run and run.status not in {"success", "skipped"}:
                    run.status, run.error_message = "failed", error
                    run.finished_at = datetime.now(timezone.utc)
            elif job_type == "hubspot.sync" and run_id:
                run = db.scalar(select(IntegrationSyncRun).where(
                    IntegrationSyncRun.id == uuid.UUID(run_id),
                    IntegrationSyncRun.workspace_id == workspace_id))
                if run and run.status != "success":
                    run.status, run.error_message = "failed", error
                    run.completed_at = datetime.now(timezone.utc)
        else:
            job.status, job.last_error = "pending", error
            job.available_at = datetime.now(timezone.utc) + timedelta(seconds=min(900, 2 ** job.attempts * 5))
            run_id = payload.get("run_id")
            if job_type == "hubspot.sync" and run_id:
                run = db.scalar(select(IntegrationSyncRun).where(
                    IntegrationSyncRun.id == uuid.UUID(run_id),
                    IntegrationSyncRun.workspace_id == workspace_id))
                if run and run.status != "success":
                    run.status, run.error_message = "retrying", error
        db.commit()
    return True


def job_idempotency_key(workspace_id: uuid.UUID, automation_id: uuid.UUID, event: str, entity_id: str) -> str:
    raw = f"{workspace_id}:{automation_id}:{event}:{entity_id}"
    return hashlib.sha256(raw.encode()).hexdigest()
