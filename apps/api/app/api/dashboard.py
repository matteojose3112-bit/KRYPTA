from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Literal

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


ANALYTICS_PERIODS = {"7d": 7, "30d": 30, "90d": 90, "12m": 365}


def _bucket_start(value: datetime, period: str):
    day = value.date()
    if period in {"7d", "30d"}:
        return day
    if period == "90d":
        return day - timedelta(days=day.weekday())
    return day.replace(day=1)


def _bucket_label(value, period: str) -> str:
    return value.isoformat() if period in {"7d", "30d"} else value.strftime("%Y-%m-%d")


@router.get("/analytics")
def dashboard_analytics(
    period: Literal["7d", "30d", "90d", "12m"] = Query(default="30d"),
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
) -> dict:
    """Return workspace-scoped trend, funnel and lead-source analytics.

    Lead qualification is based on each lead's current status, not an inferred
    historical conversion timestamp. Deal trends count creations, not closures.
    """
    today = datetime.now(timezone.utc).date()
    days = ANALYTICS_PERIODS[period]
    if period == "12m":
        month = today.month - 11
        year = today.year
        while month <= 0:
            month += 12
            year -= 1
        since_date = today.replace(year=year, month=month, day=1)
    else:
        since_date = today - timedelta(days=days - 1)
    since = datetime.combine(since_date, datetime.min.time(), tzinfo=timezone.utc)

    leads = list(db.scalars(select(Lead).where(
        Lead.workspace_id == membership.workspace_id, Lead.created_at >= since
    )).all())
    deals = list(db.scalars(select(Deal).where(
        Deal.workspace_id == membership.workspace_id, Deal.created_at >= since
    )).all())
    stages = list(db.scalars(select(PipelineStage).where(
        PipelineStage.workspace_id == membership.workspace_id
    )).all())
    stage_by_id = {stage.id: stage for stage in stages}

    if period in {"7d", "30d"}:
        first_bucket = since_date
        bucket_count = days
        bucket_dates = [first_bucket + timedelta(days=i) for i in range(bucket_count)]
    elif period == "90d":
        first_bucket = since_date - timedelta(days=since_date.weekday())
        last_bucket = today - timedelta(days=today.weekday())
        bucket_dates = []
        cursor = first_bucket
        while cursor <= last_bucket:
            bucket_dates.append(cursor)
            cursor += timedelta(days=7)
    else:
        first_bucket = since_date.replace(day=1)
        bucket_dates = []
        cursor = first_bucket
        for _ in range(12):
            bucket_dates.append(cursor)
            if cursor.month == 12:
                cursor = cursor.replace(year=cursor.year + 1, month=1)
            else:
                cursor = cursor.replace(month=cursor.month + 1)

    lead_trend = {bucket: 0 for bucket in bucket_dates}
    deal_trend = {bucket: 0 for bucket in bucket_dates}
    for lead in leads:
        bucket = _bucket_start(lead.created_at, period)
        if bucket in lead_trend:
            lead_trend[bucket] += 1
    for deal in deals:
        bucket = _bucket_start(deal.created_at, period)
        if bucket in deal_trend:
            deal_trend[bucket] += 1

    statuses = ("new", "contacted", "qualified", "disqualified")
    status_counts = {status: 0 for status in statuses}
    sources = {}
    for lead in leads:
        if lead.status in status_counts:
            status_counts[lead.status] += 1
        source = (lead.source or "").strip() or "Unspecified"
        row = sources.setdefault(source, {"source": source, "leads": 0, "qualified": 0})
        row["leads"] += 1
        if lead.status == "qualified":
            row["qualified"] += 1
    source_rows = sorted(sources.values(), key=lambda row: (-row["leads"], row["source"].lower()))
    for row in source_rows:
        row["qualification_rate"] = round(row["qualified"] / row["leads"] * 100, 1) if row["leads"] else 0

    stage_rows = []
    for stage in sorted(stages, key=lambda item: item.position):
        stage_deals = [deal for deal in deals if deal.stage_id == stage.id]
        stage_rows.append({
            "stage_id": str(stage.id), "stage": stage.name, "deal_count": len(stage_deals),
            "value_by_currency": _money_by_currency(stage_deals),
            "is_won": stage.is_won, "is_lost": stage.is_lost,
        })

    won_count = sum(1 for deal in deals if stage_by_id.get(deal.stage_id) and stage_by_id[deal.stage_id].is_won)
    lost_count = sum(1 for deal in deals if stage_by_id.get(deal.stage_id) and stage_by_id[deal.stage_id].is_lost)
    return {
        "period": period,
        "period_start": since.isoformat(),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "totals": {
            "leads_created": len(leads), "deals_created": len(deals),
            "qualified_leads": status_counts["qualified"],
            "won_deals_in_created_cohort": won_count,
            "lost_deals_in_created_cohort": lost_count,
        },
        "trend": [{
            "bucket": _bucket_label(bucket, period),
            "leads_created": lead_trend[bucket],
            "deals_created": deal_trend[bucket],
        } for bucket in bucket_dates],
        "lead_funnel": [{"status": status, "count": status_counts[status]} for status in statuses],
        "source_performance": source_rows[:10],
        "deal_stages": stage_rows,
    }
