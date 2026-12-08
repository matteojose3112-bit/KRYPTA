from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Literal
import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.deps.auth import get_current_membership
from app.models.activity import Activity
from app.models.deal import Deal
from app.models.lead import Lead
from app.models.membership import Membership
from app.models.pipeline_stage import PipelineStage
from app.models.user import User

router = APIRouter(prefix="/dashboard", tags=["dashboard"])

PERIOD_DAYS = {"7d": 7, "30d": 30, "90d": 90, "all": None}


def _money_by_currency(deals: list[Deal]) -> list[dict]:
    totals: dict[str, Decimal] = {}
    for deal in deals:
        totals[deal.currency] = totals.get(deal.currency, Decimal("0")) + Decimal(deal.amount or 0)
    return [{"currency": currency, "amount": str(amount.quantize(Decimal("0.01")))}
            for currency, amount in sorted(totals.items())]


@router.get("/summary")
def dashboard_summary(
    period: Literal["7d", "30d", "90d", "all"] = Query(default="30d"),
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
) -> dict:
    workspace_id = membership.workspace_id
    days = PERIOD_DAYS[period]
    since = datetime.now(timezone.utc) - timedelta(days=days) if days else None

    leads = list(db.scalars(select(Lead).where(Lead.workspace_id == workspace_id)).all())
    deals = list(db.scalars(select(Deal).where(Deal.workspace_id == workspace_id)).all())
    stages = list(db.scalars(select(PipelineStage).where(
        PipelineStage.workspace_id == workspace_id
    ).order_by(PipelineStage.position)).all())

    stage_by_id = {stage.id: stage for stage in stages}
    open_deals = [deal for deal in deals
                  if not stage_by_id.get(deal.stage_id, None)
                  or (not stage_by_id[deal.stage_id].is_won and not stage_by_id[deal.stage_id].is_lost)]
    won_deals = [deal for deal in deals if stage_by_id.get(deal.stage_id) and stage_by_id[deal.stage_id].is_won]
    lost_deals = [deal for deal in deals if stage_by_id.get(deal.stage_id) and stage_by_id[deal.stage_id].is_lost]
    decided = len(won_deals) + len(lost_deals)

    recent_leads = [lead for lead in leads if since is None or lead.created_at >= since]
    recent_deals = [deal for deal in deals if since is None or deal.created_at >= since]

    lead_status_counts = {status: sum(1 for lead in leads if lead.status == status)
                          for status in ("new", "contacted", "qualified", "disqualified")}

    stage_summary = []
    for stage in stages:
        stage_deals = [deal for deal in deals if deal.stage_id == stage.id]
        stage_summary.append({
            "id": str(stage.id),
            "name": stage.name,
            "position": stage.position,
            "probability": stage.probability,
            "is_won": stage.is_won,
            "is_lost": stage.is_lost,
            "deal_count": len(stage_deals),
            "value_by_currency": _money_by_currency(stage_deals),
        })

    activity_query = select(Activity).where(Activity.workspace_id == workspace_id)
    if since is not None:
        activity_query = activity_query.where(Activity.created_at >= since)
    activity_rows = list(db.scalars(activity_query.order_by(
        Activity.created_at.desc(), Activity.id.desc()
    ).limit(12)).all())
    actor_ids = {row.actor_user_id for row in activity_rows if row.actor_user_id}
    actors = {}
    if actor_ids:
        actors = {user.id: user.full_name for user in db.scalars(
            select(User).where(User.id.in_(actor_ids))
        ).all()}

    return {
        "period": period,
        "period_start": since.isoformat() if since else None,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "leads_total": len(leads),
        "new_leads": len(recent_leads),
        "qualified_leads": lead_status_counts["qualified"],
        "lead_status_counts": lead_status_counts,
        "new_deals": len(recent_deals),
        "open_deals_count": len(open_deals),
        "open_pipeline_by_currency": _money_by_currency(open_deals),
        "won_deals_count": len(won_deals),
        "lost_deals_count": len(lost_deals),
        "won_revenue_by_currency": _money_by_currency(won_deals),
        "win_rate": round((len(won_deals) / decided) * 100, 1) if decided else None,
        "deal_stages": stage_summary,
        "recent_activity": [{
            "id": str(row.id),
            "actor_user_id": str(row.actor_user_id) if row.actor_user_id else None,
            "actor_name": actors.get(row.actor_user_id, "Former or unavailable member"),
            "entity_type": row.entity_type,
            "entity_id": str(row.entity_id),
            "action": row.action,
            "summary": row.summary,
            "created_at": row.created_at.isoformat() if row.created_at else None,
        } for row in activity_rows],
    }
