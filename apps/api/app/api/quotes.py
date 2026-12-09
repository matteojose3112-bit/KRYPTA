import uuid
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Literal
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
from app.models.quote import Quote, QuoteLineItem
from app.models.user import User

QuoteStatus = Literal["draft", "sent", "approved", "rejected", "expired"]
CENT = Decimal("0.01")

class LineItemInput(BaseModel):
    description: str = Field(min_length=1, max_length=240)
    quantity: Decimal = Field(gt=0, le=Decimal("999999999"))
    unit_price: Decimal = Field(ge=0, le=Decimal("999999999999"))
    @field_validator("description", mode="before")
    @classmethod
    def clean_description(cls, value):
        return value.strip() if isinstance(value, str) else value

class QuoteCreate(BaseModel):
    title: str = Field(min_length=3, max_length=180)
    currency: str = Field(default="USD", min_length=3, max_length=3)
    customer_name: str | None = Field(default=None, max_length=160)
    customer_email: str | None = Field(default=None, max_length=254)
    lead_id: uuid.UUID | None = None
    company_id: uuid.UUID | None = None
    contact_id: uuid.UUID | None = None
    valid_until: date | None = None
    notes: str | None = Field(default=None, max_length=10000)
    items: list[LineItemInput] = Field(min_length=1, max_length=100)
    @field_validator("title", mode="before")
    @classmethod
    def clean_title(cls, value): return value.strip() if isinstance(value, str) else value
    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value): return value.upper()
    @field_validator("customer_email")
    @classmethod
    def normalize_email(cls, value): return value.strip().lower() if value else value

class QuoteUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=180)
    customer_name: str | None = Field(default=None, max_length=160)
    customer_email: str | None = Field(default=None, max_length=254)
    lead_id: uuid.UUID | None = None
    company_id: uuid.UUID | None = None
    contact_id: uuid.UUID | None = None
    valid_until: date | None = None
    notes: str | None = Field(default=None, max_length=10000)
    status: QuoteStatus | None = None
    items: list[LineItemInput] | None = Field(default=None, min_length=1, max_length=100)

class LineItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    description: str
    quantity: Decimal
    unit_price: Decimal
    line_total: Decimal
    position: int

class QuoteRead(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    lead_id: uuid.UUID | None
    company_id: uuid.UUID | None
    contact_id: uuid.UUID | None
    created_by_user_id: uuid.UUID | None
    quote_number: str
    title: str
    customer_name: str | None
    customer_email: str | None
    currency: str
    status: QuoteStatus
    valid_until: date | None
    notes: str | None
    subtotal: Decimal
    total: Decimal
    created_at: datetime
    updated_at: datetime
    items: list[LineItemRead]

router = APIRouter(prefix="/quotes", tags=["quotes and proposals"])

def _get_quote(db: Session, workspace_id: uuid.UUID, quote_id: uuid.UUID) -> Quote:
    quote = db.scalar(select(Quote).where(Quote.id == quote_id, Quote.workspace_id == workspace_id))
    if quote is None:
        raise HTTPException(status_code=404, detail="Quote not found")
    return quote

def _expire_if_needed(db: Session, quote: Quote) -> None:
    if quote.status == "sent" and quote.valid_until and quote.valid_until < date.today():
        quote.status = "expired"
        db.add(Activity(workspace_id=quote.workspace_id, actor_user_id=None, entity_type="quote", entity_id=quote.id, action="expired", summary=f"Quote {quote.quote_number} expired"))
        db.commit()
        db.refresh(quote)

def _read(db: Session, quote: Quote) -> dict:
    items = list(db.scalars(select(QuoteLineItem).where(QuoteLineItem.quote_id == quote.id, QuoteLineItem.workspace_id == quote.workspace_id).order_by(QuoteLineItem.position, QuoteLineItem.id)).all())
    return {**{key: getattr(quote, key) for key in ("id","workspace_id","lead_id","company_id","contact_id","created_by_user_id","quote_number","title","customer_name","customer_email","currency","status","valid_until","notes","subtotal","total","created_at","updated_at")}, "items": items}

def _validate_lead(db: Session, workspace_id: uuid.UUID, lead_id: uuid.UUID | None) -> None:
    if lead_id and db.scalar(select(Lead.id).where(Lead.id == lead_id, Lead.workspace_id == workspace_id)) is None:
        raise HTTPException(status_code=422, detail="Linked lead must belong to this workspace")

def _validate_customer_links(db: Session, workspace_id: uuid.UUID, company_id: uuid.UUID | None, contact_id: uuid.UUID | None):
    company = db.scalar(select(Company).where(Company.id == company_id, Company.workspace_id == workspace_id)) if company_id else None
    contact = db.scalar(select(Contact).where(Contact.id == contact_id, Contact.workspace_id == workspace_id)) if contact_id else None
    if company_id and company is None: raise HTTPException(status_code=422, detail="Linked company must belong to this workspace")
    if contact_id and contact is None: raise HTTPException(status_code=422, detail="Linked contact must belong to this workspace")
    if contact and company_id and contact.company_id != company_id: raise HTTPException(status_code=422, detail="Contact must belong to the selected company")
    if contact and not company_id: company_id = contact.company_id
    return company_id, contact_id

def _replace_items(db: Session, quote: Quote, items: list[LineItemInput]) -> None:
    db.query(QuoteLineItem).filter(QuoteLineItem.quote_id == quote.id, QuoteLineItem.workspace_id == quote.workspace_id).delete(synchronize_session=False)
    subtotal = Decimal("0.00")
    for index, item in enumerate(items):
        quantity = item.quantity.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
        unit_price = item.unit_price.quantize(CENT, rounding=ROUND_HALF_UP)
        line_total = (quantity * unit_price).quantize(CENT, rounding=ROUND_HALF_UP)
        subtotal += line_total
        if subtotal > Decimal("999999999999.99"):
            raise HTTPException(status_code=422, detail="Quote total exceeds the supported currency precision")
        db.add(QuoteLineItem(quote_id=quote.id, workspace_id=quote.workspace_id, description=item.description, quantity=quantity, unit_price=unit_price, line_total=line_total, position=index))
    quote.subtotal = subtotal.quantize(CENT, rounding=ROUND_HALF_UP)
    quote.total = quote.subtotal

@router.get("", response_model=list[QuoteRead])
def list_quotes(status_filter: QuoteStatus | None = Query(default=None, alias="status"), search: str | None = Query(default=None, max_length=160), limit: int = Query(default=100, ge=1, le=200), membership: Membership = Depends(get_current_membership), db: Session = Depends(get_db)):
    query = select(Quote).where(Quote.workspace_id == membership.workspace_id).order_by(Quote.updated_at.desc()).limit(limit)
    if search:
        term = f"%{search.strip()}%"
        query = query.where(Quote.title.ilike(term) | Quote.quote_number.ilike(term) | Quote.customer_name.ilike(term) | Quote.customer_email.ilike(term))
    quotes = list(db.scalars(query).all())
    for quote in quotes: _expire_if_needed(db, quote)
    if status_filter: quotes = [quote for quote in quotes if quote.status == status_filter]
    return [_read(db, quote) for quote in quotes]

@router.post("", response_model=QuoteRead, status_code=status.HTTP_201_CREATED)
def create_quote(payload: QuoteCreate, user: User = Depends(get_current_user), membership: Membership = Depends(require_roles("owner","admin","member")), db: Session = Depends(get_db)):
    _validate_lead(db, membership.workspace_id, payload.lead_id)
    company_id, contact_id = _validate_customer_links(db, membership.workspace_id, payload.company_id, payload.contact_id)
    if payload.valid_until and payload.valid_until < date.today():
        raise HTTPException(status_code=422, detail="Validity date cannot be in the past")
    quote = Quote(workspace_id=membership.workspace_id, created_by_user_id=user.id, quote_number=f"Q-{uuid.uuid4().hex[:10].upper()}", title=payload.title, currency=payload.currency, customer_name=payload.customer_name, customer_email=payload.customer_email, lead_id=payload.lead_id, company_id=company_id, contact_id=contact_id, valid_until=payload.valid_until, notes=payload.notes)
    db.add(quote); db.flush()
    _replace_items(db, quote, payload.items)
    db.add(Activity(workspace_id=membership.workspace_id, actor_user_id=user.id, entity_type="quote", entity_id=quote.id, action="created", summary=f"Created quote {quote.quote_number}: {quote.title}"))
    db.commit(); db.refresh(quote)
    return _read(db, quote)

@router.get("/{quote_id}", response_model=QuoteRead)
def get_quote(quote_id: uuid.UUID, membership: Membership = Depends(get_current_membership), db: Session = Depends(get_db)):
    quote = _get_quote(db, membership.workspace_id, quote_id)
    _expire_if_needed(db, quote)
    return _read(db, quote)

@router.patch("/{quote_id}", response_model=QuoteRead)
def update_quote(quote_id: uuid.UUID, payload: QuoteUpdate, user: User = Depends(get_current_user), membership: Membership = Depends(require_roles("owner","admin","member")), db: Session = Depends(get_db)):
    quote = _get_quote(db, membership.workspace_id, quote_id)
    if quote.status != "draft":
        raise HTTPException(status_code=409, detail="Only draft quotes can be edited")
    changes = payload.model_dump(exclude_unset=True)
    next_status = changes.pop("status", None)
    items = changes.pop("items", None)
    if "lead_id" in changes: _validate_lead(db, membership.workspace_id, changes["lead_id"])
    if "company_id" in changes or "contact_id" in changes:
        company_id, contact_id = _validate_customer_links(db, membership.workspace_id, changes.get("company_id", quote.company_id), changes.get("contact_id", quote.contact_id))
        changes["company_id"], changes["contact_id"] = company_id, contact_id
    if changes.get("valid_until") and changes["valid_until"] < date.today():
        raise HTTPException(status_code=422, detail="Validity date cannot be in the past")
    for key, value in changes.items(): setattr(quote, key, value)
    if items is not None: _replace_items(db, quote, [LineItemInput(**item) if isinstance(item, dict) else item for item in items])
    if next_status:
        if next_status != "sent":
            raise HTTPException(status_code=422, detail="Draft quotes can only transition to sent")
        if quote.valid_until and quote.valid_until < date.today():
            raise HTTPException(status_code=409, detail="Expired quotes cannot be sent")
        quote.status = "sent"
    if changes or items is not None or next_status:
        db.add(Activity(workspace_id=membership.workspace_id, actor_user_id=user.id, entity_type="quote", entity_id=quote.id, action="updated", summary=f"Updated quote {quote.quote_number}: {quote.title}"))
    db.commit(); db.refresh(quote)
    return _read(db, quote)

@router.post("/{quote_id}/decision", response_model=QuoteRead)
def decide_quote(quote_id: uuid.UUID, decision: Literal["approved","rejected"], user: User = Depends(get_current_user), membership: Membership = Depends(require_roles("owner","admin","member")), db: Session = Depends(get_db)):
    quote = _get_quote(db, membership.workspace_id, quote_id)
    _expire_if_needed(db, quote)
    if quote.status != "sent":
        raise HTTPException(status_code=409, detail="Only sent quotes can be approved or rejected")
    if quote.valid_until and quote.valid_until < date.today():
        quote.status = "expired"
        db.commit()
        raise HTTPException(status_code=409, detail="This quote has expired")
    quote.status = decision
    db.add(Activity(workspace_id=membership.workspace_id, actor_user_id=user.id, entity_type="quote", entity_id=quote.id, action=decision, summary=f"Quote {quote.quote_number} was {decision}"))
    db.commit(); db.refresh(quote)
    return _read(db, quote)
