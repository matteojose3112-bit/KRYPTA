import uuid
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.deps.auth import get_current_membership, get_current_user, require_roles
from app.models.automation import Automation, AutomationRun
from app.models.background_job import BackgroundJob
from app.models.membership import Membership
from app.models.user import User
from app.models.worker_heartbeat import WorkerHeartbeat
from app.schemas.automation import AutomationCreate, AutomationRead, AutomationRunRead, AutomationUpdate
from app.services.automation_engine import retry_run

router = APIRouter(prefix="/automations", tags=["automations"])


@router.get("", response_model=list[AutomationRead])
def list_automations(membership: Membership = Depends(get_current_membership), db: Session = Depends(get_db)):
    return list(db.scalars(select(Automation).where(Automation.workspace_id == membership.workspace_id).order_by(Automation.created_at.desc())).all())


@router.post("", response_model=AutomationRead, status_code=status.HTTP_201_CREATED)
def create_automation(payload: AutomationCreate, user: User = Depends(get_current_user),
    membership: Membership = Depends(require_roles("owner", "admin", "member")), db: Session = Depends(get_db)):
    automation = Automation(workspace_id=membership.workspace_id, created_by_user_id=user.id,
        name=payload.name, description=payload.description, trigger_event=payload.trigger_event,
        conditions=[x.model_dump() for x in payload.conditions], actions=[x.model_dump() for x in payload.actions],
        is_active=payload.is_active)
    db.add(automation); db.commit(); db.refresh(automation)
    return automation


@router.get("/runs", response_model=list[AutomationRunRead])
def list_runs(limit: int = Query(default=50, ge=1, le=100), membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db)):
    return list(db.scalars(select(AutomationRun).where(AutomationRun.workspace_id == membership.workspace_id)
        .order_by(AutomationRun.created_at.desc()).limit(limit)).all())


@router.get("/queue")
def list_queue(status_filter: str | None = Query(default=None, alias="status", pattern="^(pending|running|succeeded|dead)$"),
    limit: int = Query(default=50, ge=1, le=100), membership: Membership = Depends(require_roles("owner", "admin")),
    db: Session = Depends(get_db)):
    query = select(BackgroundJob).where(BackgroundJob.workspace_id == membership.workspace_id)
    if status_filter:
        query = query.where(BackgroundJob.status == status_filter)
    jobs = db.scalars(query.order_by(BackgroundJob.created_at.desc()).limit(limit)).all()
    return [{"id": str(j.id), "job_type": j.job_type, "status": j.status, "attempts": j.attempts,
        "max_attempts": j.max_attempts, "available_at": j.available_at, "completed_at": j.completed_at,
        "last_error": j.last_error, "created_at": j.created_at} for j in jobs]


@router.post("/queue/{job_id}/retry")
def retry_dead_job(job_id: uuid.UUID, membership: Membership = Depends(require_roles("owner", "admin")),
    db: Session = Depends(get_db)):
    job = db.scalar(select(BackgroundJob).where(BackgroundJob.id == job_id,
        BackgroundJob.workspace_id == membership.workspace_id).with_for_update())
    if job is None: raise HTTPException(status_code=404, detail="Background job not found")
    if job.status != "dead": raise HTTPException(status_code=409, detail="Only dead-letter jobs can be retried")
    job.status, job.attempts, job.last_error = "pending", 0, None
    job.available_at, job.locked_at, job.completed_at = datetime.now(timezone.utc), None, None
    if job.job_type == "automation.run":
        run = db.get(AutomationRun, uuid.UUID(job.payload["run_id"]))
        if run and run.workspace_id == membership.workspace_id:
            run.status, run.error_message, run.finished_at = "queued", None, None
    db.commit()
    return {"id": str(job.id), "status": job.status}


@router.get("/metrics")
def queue_metrics(membership: Membership = Depends(require_roles("owner", "admin")),
                  db: Session = Depends(get_db)):
    """Return workspace queue depth and recent worker liveness for operators."""
    grouped = db.execute(
        select(BackgroundJob.status, func.count(BackgroundJob.id))
        .where(BackgroundJob.workspace_id == membership.workspace_id)
        .group_by(BackgroundJob.status)
    ).all()
    counts = {state: count for state, count in grouped}
    oldest_pending = db.scalar(
        select(func.min(BackgroundJob.created_at)).where(
            BackgroundJob.workspace_id == membership.workspace_id,
            BackgroundJob.status == "pending",
        )
    )
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=60)
    active_workers = db.scalar(
        select(func.count(WorkerHeartbeat.worker_id)).where(
            WorkerHeartbeat.status == "running",
            WorkerHeartbeat.heartbeat_at >= cutoff,
        )
    ) or 0
    return {
        "workspace_id": str(membership.workspace_id),
        "queue": {
            "pending": counts.get("pending", 0),
            "running": counts.get("running", 0),
            "succeeded": counts.get("succeeded", 0),
            "dead": counts.get("dead", 0),
        },
        "oldest_pending_at": oldest_pending,
        "active_workers": active_workers,
    }


@router.patch("/{automation_id}", response_model=AutomationRead)
def update_automation(automation_id: uuid.UUID, payload: AutomationUpdate,
    membership: Membership = Depends(require_roles("owner", "admin", "member")), db: Session = Depends(get_db)):
    automation = db.scalar(select(Automation).where(Automation.id == automation_id, Automation.workspace_id == membership.workspace_id))
    if automation is None: raise HTTPException(status_code=404, detail="Automation not found")
    changes = payload.model_dump(exclude_unset=True)
    if "conditions" in changes: changes["conditions"] = [x.model_dump() for x in payload.conditions]
    if "actions" in changes: changes["actions"] = [x.model_dump() for x in payload.actions]
    for key, value in changes.items(): setattr(automation, key, value)
    db.commit(); db.refresh(automation)
    return automation


@router.delete("/{automation_id}", status_code=204)
def delete_automation(automation_id: uuid.UUID, membership: Membership = Depends(require_roles("owner", "admin")),
    db: Session = Depends(get_db)):
    automation = db.scalar(select(Automation).where(Automation.id == automation_id, Automation.workspace_id == membership.workspace_id))
    if automation is None: raise HTTPException(status_code=404, detail="Automation not found")
    db.delete(automation); db.commit()


@router.post("/runs/{run_id}/retry", response_model=AutomationRunRead)
def retry_automation_run(run_id: uuid.UUID, membership: Membership = Depends(require_roles("owner", "admin", "member")),
    db: Session = Depends(get_db)):
    run = db.scalar(select(AutomationRun).where(AutomationRun.id == run_id, AutomationRun.workspace_id == membership.workspace_id))
    if run is None: raise HTTPException(status_code=404, detail="Execution not found")
    try: retry_run(db, membership.workspace_id, run)
    except ValueError as exc: raise HTTPException(status_code=409, detail=str(exc))
    db.commit(); db.refresh(run)
    return run
