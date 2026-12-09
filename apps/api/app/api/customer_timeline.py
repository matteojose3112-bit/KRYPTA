import uuid
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.deps.auth import get_current_membership
from app.models.activity import Activity
from app.models.campaign import Campaign
from app.models.company import Company
from app.models.contact import Contact
from app.models.deal import Deal
from app.models.gmail_send import GmailSend
from app.models.lead import Lead
from app.models.membership import Membership
from app.models.quote import Quote
from app.models.ticket import Ticket, TicketComment

router = APIRouter(prefix="/customers", tags=["customer timeline"])


def _item(item_id, event_type, title, summary, occurred_at, status=None, source_id=None):
    return {
        "id": str(item_id),
        "type": event_type,
        "title": title,
        "summary": summary,
        "occurred_at": occurred_at,
        "status": status,
        "source_id": str(source_id) if source_id else None,
    }


@router.get("/leads/{lead_id}/timeline")
def customer_timeline(
    lead_id: uuid.UUID,
    limit: int = Query(default=100, ge=1, le=250),
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
):
    """Return a lead's explicitly linked customer history, scoped to its workspace."""
    workspace_id = membership.workspace_id
    lead = db.scalar(select(Lead).where(
        Lead.id == lead_id, Lead.workspace_id == workspace_id
    ))
    if lead is None:
        raise HTTPException(status_code=404, detail="Customer not found")

    company_ids = {lead.company_id} if lead.company_id else set()
    contact_ids = {lead.contact_id} if lead.contact_id else set()
    deals = list(db.scalars(select(Deal).where(
        Deal.workspace_id == workspace_id, Deal.lead_id == lead.id
    )).all())
    for deal in deals:
        if deal.company_id: company_ids.add(deal.company_id)
        if deal.contact_id: contact_ids.add(deal.contact_id)
    company = db.scalar(select(Company).where(
        Company.id == lead.company_id, Company.workspace_id == workspace_id
    )) if lead.company_id else None
    contact = db.scalar(select(Contact).where(
        Contact.id == lead.contact_id, Contact.workspace_id == workspace_id
    )) if lead.contact_id else None
    tickets = list(db.scalars(select(Ticket).where(
        Ticket.workspace_id == workspace_id, Ticket.lead_id == lead.id
    )).all())
    quotes = list(db.scalars(select(Quote).where(
        Quote.workspace_id == workspace_id, Quote.lead_id == lead.id
    )).all())

    entity_filters = [
        (Activity.entity_type == "lead") & (Activity.entity_id == lead.id)
    ]
    if deals:
        entity_filters.append((Activity.entity_type == "deal") & Activity.entity_id.in_([x.id for x in deals]))
    if tickets:
        entity_filters.append((Activity.entity_type == "ticket") & Activity.entity_id.in_([x.id for x in tickets]))
    if quotes:
        entity_filters.append((Activity.entity_type == "quote") & Activity.entity_id.in_([x.id for x in quotes]))
    campaign = db.scalar(select(Campaign).where(
        Campaign.id == lead.campaign_id, Campaign.workspace_id == workspace_id
    )) if lead.campaign_id else None
    if campaign:
        entity_filters.append((Activity.entity_type == "campaign") & (Activity.entity_id == campaign.id))
    if company_ids:
        entity_filters.append((Activity.entity_type == "company") & Activity.entity_id.in_(company_ids))
    if contact_ids:
        entity_filters.append((Activity.entity_type == "contact") & Activity.entity_id.in_(contact_ids))

    events = []
    activities = db.scalars(select(Activity).where(
        Activity.workspace_id == workspace_id, or_(*entity_filters)
    ).order_by(Activity.created_at.desc()).limit(limit)).all()
    for activity in activities:
        events.append(_item(
            activity.id, "activity", activity.summary,
            activity.action.replace("_", " ").capitalize(), activity.created_at,
            source_id=activity.entity_id,
        ))

    for ticket in tickets:
        comments = db.scalars(select(TicketComment).where(
            TicketComment.workspace_id == workspace_id,
            TicketComment.ticket_id == ticket.id,
        ).order_by(TicketComment.created_at.desc()).limit(limit)).all()
        for comment in comments:
            events.append(_item(
                comment.id, "ticket_note", f"Note on {ticket.subject}",
                comment.body, comment.created_at, source_id=ticket.id,
            ))

    # Email is joined only by exact normalized recipient address; message bodies are never stored.
    sends = db.scalars(select(GmailSend).where(
        GmailSend.workspace_id == workspace_id,
        func.lower(GmailSend.recipient) == lead.email.lower(),
    ).order_by(GmailSend.created_at.desc()).limit(limit)).all()
    for sent in sends:
        events.append(_item(
            sent.id, "email", sent.subject,
            f"Outbound email to {sent.recipient}", sent.sent_at or sent.created_at,
            status=sent.status,
        ))

    events.sort(key=lambda event: event["occurred_at"] or datetime.min, reverse=True)
    return {
        "customer": {
            "lead_id": str(lead.id),
            "name": f"{lead.first_name} {lead.last_name}",
            "email": lead.email,
            "company": lead.company,
            "company_record": {"id": str(company.id), "name": company.name} if company else None,
            "contact": {"id": str(contact.id), "name": f"{contact.first_name} {contact.last_name}", "email": contact.email} if contact else None,
        },
        "counts": {
            "activities": len(activities),
            "deals": len(deals),
            "tickets": len(tickets),
            "quotes": len(quotes),
            "campaigns": 1 if campaign else 0,
            "emails": len(sends),
            "companies": len(company_ids),
            "contacts": len(contact_ids),
        },
        "items": events[:limit],
    }
