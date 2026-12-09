import uuid
from typing import Literal
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.deps.auth import get_current_membership, get_current_user, require_roles
from app.models.activity import Activity
from app.models.company import Company
from app.models.contact import Contact
from app.models.lead import Lead
from app.models.membership import Membership
from app.models.ticket import Ticket, TicketComment
from app.models.user import User

TicketStatus = Literal["open", "in_progress", "waiting", "resolved", "closed"]
TicketPriority = Literal["low", "normal", "high", "urgent"]

class TicketCreate(BaseModel):
    subject: str = Field(min_length=3, max_length=180)
    description: str = Field(min_length=1, max_length=10000)
    priority: TicketPriority = "normal"
    customer_name: str | None = Field(default=None, max_length=160)
    customer_email: str | None = Field(default=None, max_length=254)
    lead_id: uuid.UUID | None = None
    company_id: uuid.UUID | None = None
    contact_id: uuid.UUID | None = None
    assigned_to_user_id: uuid.UUID | None = None
    @field_validator("subject", "description", mode="before")
    @classmethod
    def trim_text(cls, value): return value.strip() if isinstance(value, str) else value
    @field_validator("customer_email")
    @classmethod
    def normalize_email(cls, value): return value.strip().lower() if value else value

class TicketUpdate(BaseModel):
    subject: str | None = Field(default=None, min_length=3, max_length=180)
    description: str | None = Field(default=None, min_length=1, max_length=10000)
    status: TicketStatus | None = None
    priority: TicketPriority | None = None
    assigned_to_user_id: uuid.UUID | None = None
    company_id: uuid.UUID | None = None
    contact_id: uuid.UUID | None = None

class CommentCreate(BaseModel):
    body: str = Field(min_length=1, max_length=5000)
    @field_validator("body", mode="before")
    @classmethod
    def trim_body(cls, value): return value.strip() if isinstance(value, str) else value

class CommentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    ticket_id: uuid.UUID
    author_user_id: uuid.UUID | None
    body: str
    created_at: datetime

class TicketRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    workspace_id: uuid.UUID
    lead_id: uuid.UUID | None
    company_id: uuid.UUID | None
    contact_id: uuid.UUID | None
    created_by_user_id: uuid.UUID | None
    assigned_to_user_id: uuid.UUID | None
    subject: str
    description: str
    status: TicketStatus
    priority: TicketPriority
    customer_name: str | None
    customer_email: str | None
    created_at: datetime
    updated_at: datetime

router = APIRouter(prefix="/tickets", tags=["customer operations"])

def _member(db: Session, workspace_id: uuid.UUID, user_id: uuid.UUID | None) -> None:
    if user_id and db.scalar(select(Membership.id).where(Membership.workspace_id == workspace_id, Membership.user_id == user_id)) is None:
        raise HTTPException(status_code=422, detail="Assigned user must belong to this workspace")

def _validate_customer_links(db: Session, workspace_id: uuid.UUID, company_id: uuid.UUID | None, contact_id: uuid.UUID | None):
    company = db.scalar(select(Company).where(Company.id == company_id, Company.workspace_id == workspace_id)) if company_id else None
    contact = db.scalar(select(Contact).where(Contact.id == contact_id, Contact.workspace_id == workspace_id)) if contact_id else None
    if company_id and company is None: raise HTTPException(status_code=422, detail="Linked company must belong to this workspace")
    if contact_id and contact is None: raise HTTPException(status_code=422, detail="Linked contact must belong to this workspace")
    if contact and company_id and contact.company_id != company_id: raise HTTPException(status_code=422, detail="Contact must belong to the selected company")
    if contact and not company_id: company_id = contact.company_id
    return company_id, contact_id

def _ticket(db: Session, workspace_id: uuid.UUID, ticket_id: uuid.UUID) -> Ticket:
    item = db.scalar(select(Ticket).where(Ticket.id == ticket_id, Ticket.workspace_id == workspace_id))
    if item is None: raise HTTPException(status_code=404, detail="Ticket not found")
    return item

@router.get("", response_model=list[TicketRead])
def list_tickets(status_filter: TicketStatus | None = Query(default=None, alias="status"),
                 priority: TicketPriority | None = None, assigned_to: uuid.UUID | None = None,
                 search: str | None = Query(default=None, max_length=160),
                 limit: int = Query(default=100, ge=1, le=200),
                 membership: Membership = Depends(get_current_membership), db: Session = Depends(get_db)):
    query = select(Ticket).where(Ticket.workspace_id == membership.workspace_id).order_by(Ticket.updated_at.desc()).limit(limit)
    if status_filter: query = query.where(Ticket.status == status_filter)
    if priority: query = query.where(Ticket.priority == priority)
    if assigned_to: query = query.where(Ticket.assigned_to_user_id == assigned_to)
    if search:
        term = f"%{search.strip()}%"
        query = query.where(Ticket.subject.ilike(term) | Ticket.customer_name.ilike(term) | Ticket.customer_email.ilike(term))
    return list(db.scalars(query).all())

@router.post("", response_model=TicketRead, status_code=status.HTTP_201_CREATED)
def create_ticket(payload: TicketCreate, user: User = Depends(get_current_user),
                  membership: Membership = Depends(require_roles("owner", "admin", "member")), db: Session = Depends(get_db)):
    _member(db, membership.workspace_id, payload.assigned_to_user_id)
    if payload.lead_id and db.scalar(select(Lead.id).where(Lead.id == payload.lead_id, Lead.workspace_id == membership.workspace_id)) is None:
        raise HTTPException(status_code=422, detail="Linked lead must belong to this workspace")
    data = payload.model_dump()
    data["company_id"], data["contact_id"] = _validate_customer_links(db, membership.workspace_id, data.get("company_id"), data.get("contact_id"))
    ticket = Ticket(**data, workspace_id=membership.workspace_id, created_by_user_id=user.id)
    db.add(ticket); db.flush()
    db.add(Activity(workspace_id=membership.workspace_id, actor_user_id=user.id, entity_type="ticket", entity_id=ticket.id, action="created", summary=f"Created support ticket: {ticket.subject}"))
    db.commit(); db.refresh(ticket)
    return ticket

@router.get("/{ticket_id}", response_model=TicketRead)
def get_ticket(ticket_id: uuid.UUID, membership: Membership = Depends(get_current_membership), db: Session = Depends(get_db)):
    return _ticket(db, membership.workspace_id, ticket_id)

@router.patch("/{ticket_id}", response_model=TicketRead)
def update_ticket(ticket_id: uuid.UUID, payload: TicketUpdate, user: User = Depends(get_current_user),
                  membership: Membership = Depends(require_roles("owner", "admin", "member")), db: Session = Depends(get_db)):
    ticket = _ticket(db, membership.workspace_id, ticket_id)
    changes = payload.model_dump(exclude_unset=True)
    if "assigned_to_user_id" in changes: _member(db, membership.workspace_id, changes["assigned_to_user_id"])
    if "company_id" in changes or "contact_id" in changes:
        company_id, contact_id = _validate_customer_links(db, membership.workspace_id, changes.get("company_id", ticket.company_id), changes.get("contact_id", ticket.contact_id))
        changes["company_id"], changes["contact_id"] = company_id, contact_id
    if "company_id" in changes or "contact_id" in changes:
        company_id, contact_id = _validate_customer_links(db, membership.workspace_id, changes.get("company_id", ticket.company_id), changes.get("contact_id", ticket.contact_id))
        changes["company_id"], changes["contact_id"] = company_id, contact_id
    before = {key: str(getattr(ticket, key)) if getattr(ticket, key) is not None else None for key in changes}
    for key, value in changes.items(): setattr(ticket, key, value)
    if changes:
        db.add(Activity(workspace_id=membership.workspace_id, actor_user_id=user.id, entity_type="ticket", entity_id=ticket.id, action="updated", summary=f"Updated support ticket: {ticket.subject}", details={"before": before, "changed": list(changes)}))
    db.commit(); db.refresh(ticket)
    return ticket

@router.get("/{ticket_id}/comments", response_model=list[CommentRead])
def list_comments(ticket_id: uuid.UUID, membership: Membership = Depends(get_current_membership), db: Session = Depends(get_db)):
    _ticket(db, membership.workspace_id, ticket_id)
    return list(db.scalars(select(TicketComment).where(TicketComment.ticket_id == ticket_id, TicketComment.workspace_id == membership.workspace_id).order_by(TicketComment.created_at.asc())).all())

@router.post("/{ticket_id}/comments", response_model=CommentRead, status_code=status.HTTP_201_CREATED)
def add_comment(ticket_id: uuid.UUID, payload: CommentCreate, user: User = Depends(get_current_user),
                membership: Membership = Depends(require_roles("owner", "admin", "member")), db: Session = Depends(get_db)):
    ticket = _ticket(db, membership.workspace_id, ticket_id)
    comment = TicketComment(workspace_id=membership.workspace_id, ticket_id=ticket.id, author_user_id=user.id, body=payload.body)
    db.add(comment)
    db.add(Activity(workspace_id=membership.workspace_id, actor_user_id=user.id, entity_type="ticket", entity_id=ticket.id, action="commented", summary=f"Added a note to: {ticket.subject}"))
    db.commit(); db.refresh(comment)
    return comment
