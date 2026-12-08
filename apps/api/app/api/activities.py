import uuid
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.deps.auth import get_current_membership
from app.models.activity import Activity
from app.models.lead import Lead
from app.models.membership import Membership

router = APIRouter(prefix="/activity", tags=["activity"])


class ActivityRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    actor_user_id: uuid.UUID | None
    entity_type: str
    entity_id: uuid.UUID
    action: str
    summary: str
    details: dict | None
    created_at: datetime


@router.get("/leads/{lead_id}", response_model=list[ActivityRead])
def lead_activity(lead_id: uuid.UUID, membership: Membership = Depends(get_current_membership),
                  db: Session = Depends(get_db)):
    lead = db.scalar(select(Lead.id).where(Lead.id == lead_id, Lead.workspace_id == membership.workspace_id))
    if lead is None:
        raise HTTPException(status_code=404, detail="Lead not found")
    return list(db.scalars(select(Activity).where(
        Activity.workspace_id == membership.workspace_id, Activity.entity_type == "lead",
        Activity.entity_id == lead_id).order_by(Activity.created_at.desc()).limit(100)).all())


@router.get("", response_model=list[ActivityRead])
def workspace_activity(limit: int = Query(default=50, ge=1, le=100),
                       membership: Membership = Depends(get_current_membership), db: Session = Depends(get_db)):
    return list(db.scalars(select(Activity).where(Activity.workspace_id == membership.workspace_id)
                           .order_by(Activity.created_at.desc()).limit(limit)).all())
