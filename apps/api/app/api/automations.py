import uuid
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.deps.auth import get_current_membership, get_current_user, require_roles
from app.models.automation import Automation, AutomationRun
from app.models.membership import Membership
from app.models.user import User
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
