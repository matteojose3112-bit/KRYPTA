import uuid
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.deps.auth import get_current_membership, get_current_user, require_roles
from app.models.activity import Activity
from app.models.deal import Deal
from app.models.ticket import Ticket
from app.models.quote import Quote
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



@router.get("/duplicates")
def lead_duplicates(membership: Membership = Depends(get_current_membership), db: Session = Depends(get_db)):
    """Return high-confidence lead duplicates based on normalized email only."""
    rows = list(db.scalars(select(Lead).where(Lead.workspace_id == membership.workspace_id)
                           .order_by(Lead.email, Lead.created_at)).all())
    grouped = {}
    for row in rows:
        key = row.email.strip().casefold()
        grouped.setdefault(key, []).append(row)
    candidates = []
    for matches in grouped.values():
        if len(matches) < 2:
            continue
        target = matches[0]
        for source in matches[1:]:
            candidates.append({
                "source_id": str(source.id), "source_name": f"{source.first_name} {source.last_name}",
                "target_id": str(target.id), "target_name": f"{target.first_name} {target.last_name}",
                "match_basis": "matching_email", "confidence": 100,
            })
    return candidates[:250]


def _combine_notes(target_notes: str | None, source_notes: str | None) -> str | None:
    if not source_notes: return target_notes
    if not target_notes: return source_notes
    if source_notes.strip() in target_notes: return target_notes
    return f"{target_notes.rstrip()}\n\n--- Merged record notes ---\n{source_notes.strip()}"


def _lead_merge_summary(db: Session, workspace_id: uuid.UUID, source: Lead, target: Lead) -> dict:
    counts = {}
    for key, model in (("deals", Deal), ("tickets", Ticket), ("quotes", Quote)):
        counts[key] = db.scalar(select(func.count()).select_from(model).where(
            model.workspace_id == workspace_id, model.lead_id == source.id)) or 0
    counts["activities"] = db.scalar(select(func.count()).select_from(Activity).where(
        Activity.workspace_id == workspace_id, Activity.entity_type == "lead",
        Activity.entity_id == source.id)) or 0
    conflicts = []
    for field, label in (("company_id", "Company"), ("contact_id", "Contact"), ("campaign_id", "Campaign")):
        left, right = getattr(source, field), getattr(target, field)
        if left and right and left != right:
            conflicts.append(f"{label} associations differ; reconcile them before merging")
    fields = []
    for field in ("first_name", "last_name", "email", "company", "source", "status", "notes"):
        source_value, target_value = getattr(source, field), getattr(target, field)
        result = _combine_notes(target_value, source_value) if field == "notes" else (target_value if target_value not in (None, "") else source_value)
        decision = "combine_notes" if field == "notes" and source_value and target_value else ("keep_target" if target_value not in (None, "") else "use_source")
        fields.append({"field": field, "source": source_value, "target": target_value, "result": result, "decision": decision})
    return {"source": {"id": str(source.id), "name": f"{source.first_name} {source.last_name}"},
            "target": {"id": str(target.id), "name": f"{target.first_name} {target.last_name}"},
            "counts": counts, "fields": fields, "conflicts": conflicts,
            "can_merge": not conflicts and source.id != target.id}


@router.get("/{lead_id}/merge-preview")
def lead_merge_preview(lead_id: uuid.UUID, target_lead_id: uuid.UUID,
                       membership: Membership = Depends(get_current_membership), db: Session = Depends(get_db)):
    source = db.scalar(select(Lead).where(Lead.id == lead_id, Lead.workspace_id == membership.workspace_id))
    target = db.scalar(select(Lead).where(Lead.id == target_lead_id, Lead.workspace_id == membership.workspace_id))
    if source is None or target is None:
        raise HTTPException(status_code=404, detail="Lead not found")
    if source.email.casefold() != target.email.casefold():
        raise HTTPException(status_code=409, detail="Lead merges require an exact normalized email match")
    return _lead_merge_summary(db, membership.workspace_id, source, target)


@router.post("/{lead_id}/merge", response_model=LeadRead)
def merge_lead(lead_id: uuid.UUID, target_lead_id: uuid.UUID,
               user: User = Depends(get_current_user),
               membership: Membership = Depends(require_roles("owner", "admin")), db: Session = Depends(get_db)):
    source = db.scalar(select(Lead).where(Lead.id == lead_id, Lead.workspace_id == membership.workspace_id))
    target = db.scalar(select(Lead).where(Lead.id == target_lead_id, Lead.workspace_id == membership.workspace_id))
    if source is None or target is None:
        raise HTTPException(status_code=404, detail="Lead not found")
    if source.id == target.id:
        raise HTTPException(status_code=422, detail="Choose two different leads")
    if source.email.casefold() != target.email.casefold():
        raise HTTPException(status_code=409, detail="Lead merges require an exact normalized email match")
    preview = _lead_merge_summary(db, membership.workspace_id, source, target)
    if preview["conflicts"]:
        raise HTTPException(status_code=409, detail={"message": "Resolve linked-record conflicts before merging", "conflicts": preview["conflicts"]})
    for field in ("first_name", "last_name", "company", "source", "assigned_to_user_id", "campaign_id", "company_id", "contact_id"):
        if getattr(target, field) in (None, "") and getattr(source, field) not in (None, ""):
            setattr(target, field, getattr(source, field))
    target.notes = _combine_notes(target.notes, source.notes)
    status_rank = {"new": 0, "contacted": 1, "qualified": 2, "disqualified": 3}
    if status_rank.get(source.status, 0) > status_rank.get(target.status, 0):
        target.status = source.status
    for model in (Deal, Ticket, Quote):
        for linked in db.scalars(select(model).where(
            model.workspace_id == membership.workspace_id, model.lead_id == source.id)).all():
            linked.lead_id = target.id
    # Preserve the source lead's audit trail as part of the surviving customer's timeline.
    db.query(Activity).filter(Activity.workspace_id == membership.workspace_id,
                              Activity.entity_type == "lead", Activity.entity_id == source.id).update(
                                  {Activity.entity_id: target.id}, synchronize_session=False)
    _activity(db, membership.workspace_id, user.id, target, "merged",
              f"Merged duplicate lead {source.first_name} {source.last_name}",
              {"merged_lead_id": str(source.id), "source_email": source.email})
    db.delete(source)
    db.commit()
    db.refresh(target)
    return target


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
