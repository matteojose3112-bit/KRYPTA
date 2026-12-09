import uuid
from fastapi import APIRouter, Depends, HTTPException, Query, status, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.deps.auth import get_current_membership, get_current_user, require_roles
from app.models.activity import Activity
from app.models.company import Company
from app.models.contact import Contact
from app.models.deal import Deal
from app.models.lead import Lead
from app.models.membership import Membership
from app.models.pipeline_stage import PipelineStage
from app.models.user import User
from app.schemas.deal import DealCreate, DealRead, DealUpdate, StageRead
from app.services.automation_engine import dispatch_event

router = APIRouter(tags=["sales pipeline"])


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


def _deal_event_data(deal: Deal) -> dict:
    return {"id": deal.id, "title": deal.title, "amount": str(deal.amount), "currency": deal.currency,
            "stage_id": deal.stage_id, "lead_id": deal.lead_id, "owner_user_id": deal.owner_user_id,
            "company_id": deal.company_id, "contact_id": deal.contact_id}


@router.get("/pipeline/stages", response_model=list[StageRead])
def list_stages(membership: Membership = Depends(get_current_membership), db: Session = Depends(get_db)):
    return list(db.scalars(select(PipelineStage).where(
        PipelineStage.workspace_id == membership.workspace_id).order_by(PipelineStage.position)).all())


@router.get("/deals", response_model=list[DealRead])
def list_deals(stage_id: uuid.UUID | None = None, search: str | None = Query(default=None, max_length=180),
               membership: Membership = Depends(get_current_membership), db: Session = Depends(get_db)):
    statement = select(Deal).where(Deal.workspace_id == membership.workspace_id).order_by(Deal.created_at.desc())
    if stage_id:
        statement = statement.where(Deal.stage_id == stage_id)
    if search:
        statement = statement.where(Deal.title.ilike(f"%{search.strip()}%"))
    return list(db.scalars(statement.limit(100)).all())


def _validate_refs(db: Session, workspace_id: uuid.UUID, stage_id: uuid.UUID,
                   lead_id: uuid.UUID | None, owner_id: uuid.UUID | None,
                   company_id: uuid.UUID | None, contact_id: uuid.UUID | None):
    stage = db.scalar(select(PipelineStage).where(PipelineStage.id == stage_id,
                                                  PipelineStage.workspace_id == workspace_id))
    if stage is None:
        raise HTTPException(status_code=422, detail="Pipeline stage is not in this workspace")
    if lead_id and db.scalar(select(Lead.id).where(Lead.id == lead_id, Lead.workspace_id == workspace_id)) is None:
        raise HTTPException(status_code=422, detail="Lead is not in this workspace")
    _validate_customer_refs(db, workspace_id, company_id, contact_id)
    if owner_id and db.scalar(select(Membership.id).where(
        Membership.user_id == owner_id, Membership.workspace_id == workspace_id)) is None:
        raise HTTPException(status_code=422, detail="Deal owner must belong to this workspace")


@router.post("/deals", response_model=DealRead, status_code=status.HTTP_201_CREATED)
def create_deal(payload: DealCreate, user: User = Depends(get_current_user),
                membership: Membership = Depends(require_roles("owner", "admin", "member")),
                db: Session = Depends(get_db)):
    _validate_refs(db, membership.workspace_id, payload.stage_id, payload.lead_id, payload.owner_user_id, payload.company_id, payload.contact_id)
    deal_data = payload.model_dump()
    deal_data["company_id"] = _validate_customer_refs(db, membership.workspace_id, payload.company_id, payload.contact_id)
    deal = Deal(**deal_data, workspace_id=membership.workspace_id, created_by_user_id=user.id)
    db.add(deal); db.flush()
    db.add(Activity(workspace_id=membership.workspace_id, actor_user_id=user.id, entity_type="deal",
                    entity_id=deal.id, action="created", summary=f"Created deal {deal.title}"))
    dispatch_event(db, membership.workspace_id, "deal.created", "deal", _deal_event_data(deal))
    db.commit(); db.refresh(deal)
    return deal


@router.get("/deals/{deal_id}", response_model=DealRead)
def get_deal(deal_id: uuid.UUID, membership: Membership = Depends(get_current_membership),
             db: Session = Depends(get_db)):
    deal = db.scalar(select(Deal).where(
        Deal.id == deal_id, Deal.workspace_id == membership.workspace_id
    ))
    if deal is None:
        raise HTTPException(status_code=404, detail="Deal not found")
    return deal


@router.patch("/deals/{deal_id}", response_model=DealRead)
def update_deal(deal_id: uuid.UUID, payload: DealUpdate, user: User = Depends(get_current_user),
                membership: Membership = Depends(require_roles("owner", "admin", "member")),
                db: Session = Depends(get_db)):
    deal = db.scalar(select(Deal).where(Deal.id == deal_id, Deal.workspace_id == membership.workspace_id))
    if deal is None:
        raise HTTPException(status_code=404, detail="Deal not found")
    changes = payload.model_dump(exclude_unset=True)
    stage_id = changes.get("stage_id", deal.stage_id)
    lead_id = changes.get("lead_id", deal.lead_id)
    owner_id = changes.get("owner_user_id", deal.owner_user_id)
    company_id = changes.get("company_id", deal.company_id)
    contact_id = changes.get("contact_id", deal.contact_id)
    _validate_refs(db, membership.workspace_id, stage_id, lead_id, owner_id, company_id, contact_id)
    if "company_id" in changes or "contact_id" in changes:
        changes["company_id"] = _validate_customer_refs(db, membership.workspace_id, company_id, contact_id)
    previous_stage = deal.stage_id
    for field, value in changes.items():
        setattr(deal, field, value)
    db.add(Activity(workspace_id=membership.workspace_id, actor_user_id=user.id, entity_type="deal",
                    entity_id=deal.id, action="updated", summary=f"Updated deal {deal.title}",
                    details={"changed": list(changes)}))
    if "stage_id" in changes and previous_stage != deal.stage_id:
        event_data = _deal_event_data(deal)
        event_data["previous_stage_id"] = previous_stage
        dispatch_event(db, membership.workspace_id, "deal.stage_changed", "deal", event_data)
    db.commit(); db.refresh(deal)
    return deal


@router.delete("/deals/{deal_id}", status_code=204)
def delete_deal(deal_id: uuid.UUID, user: User = Depends(get_current_user),
                membership: Membership = Depends(require_roles("owner", "admin", "member")),
                db: Session = Depends(get_db)):
    deal = db.scalar(select(Deal).where(Deal.id == deal_id, Deal.workspace_id == membership.workspace_id))
    if deal is None:
        raise HTTPException(status_code=404, detail="Deal not found")
    db.add(Activity(workspace_id=membership.workspace_id, actor_user_id=user.id, entity_type="deal",
                    entity_id=deal.id, action="deleted", summary=f"Deleted deal {deal.title}"))
    db.delete(deal); db.commit()
    return Response(status_code=204)
