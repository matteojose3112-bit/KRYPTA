import uuid
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.deps.auth import get_current_membership, get_current_user, require_roles
from app.models.activity import Activity
from app.models.campaign import Campaign
from app.models.company import Company
from app.models.contact import Contact
from app.models.lead import Lead
from app.models.membership import Membership
from app.models.user import User
from app.schemas.lead import LeadCreate, LeadRead, LeadStatus, LeadUpdate
from app.services.automation_engine import dispatch_event

router = APIRouter(prefix="/leads", tags=["leads"])


def _ensure_workspace_member(db: Session, workspace_id: uuid.UUID, user_id: uuid.UUID | None) -> None:
    if user_id and db.scalar(select(Membership.id).where(
        Membership.workspace_id == workspace_id, Membership.user_id == user_id)) is None:
        raise HTTPException(status_code=422, detail="Assigned user must belong to this workspace")


def _validate_customer_refs(db: Session, workspace_id: uuid.UUID, company_id: uuid.UUID | None,
                            contact_id: uuid.UUID | None) -> uuid.UUID | None:
    company = db.scalar(select(Company).where(
        Company.id == company_id, Company.workspace_id == workspace_id
    )) if company_id else None
    if company_id and company is None:
        raise HTTPException(status_code=422, detail="Company must belong to this workspace")
    contact = db.scalar(select(Contact).where(
        Contact.id == contact_id, Contact.workspace_id == workspace_id
    )) if contact_id else None
    if contact_id and contact is None:
        raise HTTPException(status_code=422, detail="Contact must belong to this workspace")
    if contact:
        if company_id is None:
            return contact.company_id
        if contact.company_id != company_id:
            raise HTTPException(status_code=422, detail="Contact must belong to the selected company")
    return company_id


def _activity(db: Session, workspace_id: uuid.UUID, actor_id: uuid.UUID, lead: Lead,
              action: str, summary: str, details: dict | None = None) -> None:
    db.add(Activity(workspace_id=workspace_id, actor_user_id=actor_id, entity_type="lead",
                    entity_id=lead.id, action=action, summary=summary, details=details))


def _lead_event_data(lead: Lead) -> dict:
    return {"id": lead.id, "first_name": lead.first_name, "last_name": lead.last_name, "email": lead.email,
            "company": lead.company, "source": lead.source, "status": lead.status,
            "assigned_to_user_id": lead.assigned_to_user_id, "campaign_id": lead.campaign_id,
            "company_id": lead.company_id, "contact_id": lead.contact_id}


@router.get("", response_model=list[LeadRead])
def list_leads(status_filter: LeadStatus | None = Query(default=None, alias="status"),
               search: str | None = Query(default=None, max_length=160),
               assigned_to: uuid.UUID | None = None,
               limit: int = Query(default=50, ge=1, le=100), offset: int = Query(default=0, ge=0),
               membership: Membership = Depends(get_current_membership),
               db: Session = Depends(get_db)) -> list[Lead]:
    statement = select(Lead).where(Lead.workspace_id == membership.workspace_id).order_by(
        Lead.created_at.desc()).limit(limit).offset(offset)
    if status_filter:
        statement = statement.where(Lead.status == status_filter)
    if assigned_to:
        statement = statement.where(Lead.assigned_to_user_id == assigned_to)
    if search:
        term = f"%{search.strip()}%"
        statement = statement.where(Lead.first_name.ilike(term) | Lead.last_name.ilike(term)
                                   | Lead.email.ilike(term) | Lead.company.ilike(term))
    return list(db.scalars(statement).all())


@router.post("", response_model=LeadRead, status_code=status.HTTP_201_CREATED)
def create_lead(payload: LeadCreate, user: User = Depends(get_current_user),
                membership: Membership = Depends(require_roles("owner", "admin", "member")),
                db: Session = Depends(get_db)) -> Lead:
    _ensure_workspace_member(db, membership.workspace_id, payload.assigned_to_user_id)
    customer_company_id = _validate_customer_refs(db, membership.workspace_id, payload.company_id, payload.contact_id)
    if payload.campaign_id and db.scalar(select(Campaign.id).where(Campaign.id == payload.campaign_id, Campaign.workspace_id == membership.workspace_id)) is None:
        raise HTTPException(status_code=422, detail="Campaign must belong to this workspace")
    lead_data = payload.model_dump()
    lead_data["company_id"] = customer_company_id
    lead = Lead(**lead_data, workspace_id=membership.workspace_id, created_by_user_id=user.id)
    db.add(lead)
    db.flush()
    _activity(db, membership.workspace_id, user.id, lead, "created", f"Created lead {lead.first_name} {lead.last_name}")
    dispatch_event(db, membership.workspace_id, "lead.created", "lead", _lead_event_data(lead))
    db.commit()
    db.refresh(lead)
    return lead


@router.get("/{lead_id}", response_model=LeadRead)
def get_lead(lead_id: uuid.UUID, membership: Membership = Depends(get_current_membership),
             db: Session = Depends(get_db)) -> Lead:
    lead = db.scalar(select(Lead).where(Lead.id == lead_id, Lead.workspace_id == membership.workspace_id))
    if lead is None:
        raise HTTPException(status_code=404, detail="Lead not found")
    return lead


@router.patch("/{lead_id}", response_model=LeadRead)
def update_lead(lead_id: uuid.UUID, payload: LeadUpdate, user: User = Depends(get_current_user),
                membership: Membership = Depends(require_roles("owner", "admin", "member")),
                db: Session = Depends(get_db)) -> Lead:
    lead = db.scalar(select(Lead).where(Lead.id == lead_id, Lead.workspace_id == membership.workspace_id))
    if lead is None:
        raise HTTPException(status_code=404, detail="Lead not found")
    changes = payload.model_dump(exclude_unset=True)
    if "assigned_to_user_id" in changes:
        _ensure_workspace_member(db, membership.workspace_id, changes["assigned_to_user_id"])
    if changes.get("campaign_id") and db.scalar(select(Campaign.id).where(Campaign.id == changes["campaign_id"], Campaign.workspace_id == membership.workspace_id)) is None:
        raise HTTPException(status_code=422, detail="Campaign must belong to this workspace")
    customer_company_id = _validate_customer_refs(db, membership.workspace_id,
        changes.get("company_id", lead.company_id), changes.get("contact_id", lead.contact_id))
    if "company_id" in changes or "contact_id" in changes:
        changes["company_id"] = customer_company_id
    previous_status = lead.status
    before = {key: str(getattr(lead, key)) if getattr(lead, key) is not None else None for key in changes}
    for field, value in changes.items():
        setattr(lead, field, value)
    _activity(db, membership.workspace_id, user.id, lead, "updated",
              f"Updated lead {lead.first_name} {lead.last_name}", {"before": before, "changed": list(changes)})
    if "status" in changes and previous_status != lead.status:
        event_data = _lead_event_data(lead)
        event_data["previous_status"] = previous_status
        dispatch_event(db, membership.workspace_id, "lead.status_changed", "lead", event_data)
    db.commit()
    db.refresh(lead)
    return lead


@router.delete("/{lead_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_lead(lead_id: uuid.UUID, user: User = Depends(get_current_user),
                membership: Membership = Depends(require_roles("owner", "admin", "member")),
                db: Session = Depends(get_db)) -> Response:
    lead = db.scalar(select(Lead).where(Lead.id == lead_id, Lead.workspace_id == membership.workspace_id))
    if lead is None:
        raise HTTPException(status_code=404, detail="Lead not found")
    _activity(db, membership.workspace_id, user.id, lead, "deleted",
              f"Deleted lead {lead.first_name} {lead.last_name}")
    db.delete(lead)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
