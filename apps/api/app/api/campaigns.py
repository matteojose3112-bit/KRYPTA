import uuid
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.deps.auth import get_current_user, get_current_membership, require_roles
from app.models.activity import Activity
from app.models.campaign import Campaign
from app.models.deal import Deal
from app.models.lead import Lead
from app.models.membership import Membership
from app.models.pipeline_stage import PipelineStage
from app.models.user import User
from app.schemas.campaign import CampaignCreate, CampaignRead, CampaignUpdate

router = APIRouter(prefix="/campaigns", tags=["campaigns and attribution"])


def _campaign(db: Session, workspace_id: uuid.UUID, campaign_id: uuid.UUID) -> Campaign:
    row = db.scalar(select(Campaign).where(Campaign.id == campaign_id, Campaign.workspace_id == workspace_id))
    if row is None:
        raise HTTPException(status_code=404, detail="Campaign not found")
    return row


def _validate_dates(start, end):
    if start and end and end < start:
        raise HTTPException(status_code=422, detail="End date cannot be before start date")


@router.get("", response_model=list[CampaignRead])
def list_campaigns(status_filter: str | None = Query(default=None, alias="status"),
                   search: str | None = Query(default=None, max_length=160),
                   membership: Membership = Depends(get_current_membership), db: Session = Depends(get_db)):
    query = select(Campaign).where(Campaign.workspace_id == membership.workspace_id).order_by(Campaign.updated_at.desc())
    if status_filter:
        if status_filter not in {"draft", "active", "paused", "completed"}:
            raise HTTPException(status_code=422, detail="Invalid campaign status")
        query = query.where(Campaign.status == status_filter)
    if search:
        term = f"%{search.strip()}%"
        query = query.where(Campaign.name.ilike(term) | Campaign.source.ilike(term) | Campaign.campaign_code.ilike(term))
    return list(db.scalars(query.limit(200)).all())


@router.post("", response_model=CampaignRead, status_code=status.HTTP_201_CREATED)
def create_campaign(payload: CampaignCreate, user: User = Depends(get_current_user),
                    membership: Membership = Depends(require_roles("owner", "admin", "member")),
                    db: Session = Depends(get_db)):
    _validate_dates(payload.start_date, payload.end_date)
    duplicate = db.scalar(select(Campaign.id).where(Campaign.workspace_id == membership.workspace_id,
                                                     Campaign.name == payload.name))
    if duplicate:
        raise HTTPException(status_code=409, detail="A campaign with this name already exists")
    row = Campaign(**payload.model_dump(), workspace_id=membership.workspace_id, created_by_user_id=user.id)
    db.add(row); db.flush()
    db.add(Activity(workspace_id=membership.workspace_id, actor_user_id=user.id, entity_type="campaign",
                    entity_id=row.id, action="created", summary=f"Created campaign {row.name}"))
    db.commit(); db.refresh(row)
    return row


@router.get("/{campaign_id}", response_model=CampaignRead)
def get_campaign(campaign_id: uuid.UUID, membership: Membership = Depends(get_current_membership),
                 db: Session = Depends(get_db)):
    return _campaign(db, membership.workspace_id, campaign_id)


@router.patch("/{campaign_id}", response_model=CampaignRead)
def update_campaign(campaign_id: uuid.UUID, payload: CampaignUpdate, user: User = Depends(get_current_user),
                    membership: Membership = Depends(require_roles("owner", "admin", "member")),
                    db: Session = Depends(get_db)):
    row = _campaign(db, membership.workspace_id, campaign_id)
    changes = payload.model_dump(exclude_unset=True)
    _validate_dates(changes.get("start_date", row.start_date), changes.get("end_date", row.end_date))
    if "name" in changes and changes["name"] != row.name:
        duplicate = db.scalar(select(Campaign.id).where(Campaign.workspace_id == membership.workspace_id,
                                                         Campaign.name == changes["name"], Campaign.id != row.id))
        if duplicate:
            raise HTTPException(status_code=409, detail="A campaign with this name already exists")
    if "currency" in changes and changes["currency"] != row.currency:
        existing_leads = db.scalar(select(Lead.id).where(Lead.workspace_id == membership.workspace_id,
                                                         Lead.campaign_id == row.id).limit(1))
        if existing_leads:
            raise HTTPException(status_code=409, detail="Currency cannot change after leads have been attributed")
    for key, value in changes.items():
        setattr(row, key, value)
    db.add(Activity(workspace_id=membership.workspace_id, actor_user_id=user.id, entity_type="campaign",
                    entity_id=row.id, action="updated", summary=f"Updated campaign {row.name}",
                    details={"changed": list(changes)}))
    db.commit(); db.refresh(row)
    return row


@router.get("/{campaign_id}/performance")
def campaign_performance(campaign_id: uuid.UUID, membership: Membership = Depends(get_current_membership),
                         db: Session = Depends(get_db)):
    row = _campaign(db, membership.workspace_id, campaign_id)
    leads = list(db.scalars(select(Lead).where(Lead.workspace_id == membership.workspace_id,
                                               Lead.campaign_id == row.id)).all())
    lead_ids = [lead.id for lead in leads]
    deals = list(db.scalars(select(Deal).where(Deal.workspace_id == membership.workspace_id,
                                               Deal.lead_id.in_(lead_ids))).all()) if lead_ids else []
    stages = {stage.id: stage for stage in db.scalars(select(PipelineStage).where(
        PipelineStage.workspace_id == membership.workspace_id)).all()}
    won_by_currency: dict[str, Decimal] = {}
    for deal in deals:
        stage = stages.get(deal.stage_id)
        if stage and stage.is_won:
            won_by_currency[deal.currency] = won_by_currency.get(deal.currency, Decimal("0")) + Decimal(deal.amount or 0)
    same_currency_revenue = won_by_currency.get(row.currency, Decimal("0"))
    spend = Decimal(row.spend or 0)
    roas = (same_currency_revenue / spend) if spend > 0 else None
    return {
        "campaign_id": str(row.id), "campaign_name": row.name, "currency": row.currency,
        "spend": str(spend.quantize(Decimal("0.01"))), "budget": str(Decimal(row.budget or 0).quantize(Decimal("0.01"))),
        "leads": len(leads), "qualified_leads": sum(1 for lead in leads if lead.status == "qualified"),
        "qualification_rate": round(sum(1 for lead in leads if lead.status == "qualified") / len(leads) * 100, 2) if leads else 0,
        "deals": len(deals), "won_deals": sum(1 for deal in deals if stages.get(deal.stage_id) and stages[deal.stage_id].is_won),
        "won_revenue_by_currency": [{"currency": currency, "amount": str(amount.quantize(Decimal("0.01")))}
                                    for currency, amount in sorted(won_by_currency.items())],
        "same_currency_won_revenue": str(same_currency_revenue.quantize(Decimal("0.01"))),
        "roas": round(float(roas), 4) if roas is not None else None,
        "cost_per_lead": str((spend / len(leads)).quantize(Decimal("0.01"))) if leads else None,
        "attribution_model": "first-touch campaign attached to lead; deals inherit attribution through their linked lead",
    }
