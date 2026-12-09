import uuid
from datetime import date, datetime
from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field


class StageRead(BaseModel):
    id: uuid.UUID
    name: str
    position: int
    probability: int
    is_won: bool
    is_lost: bool


class DealCreate(BaseModel):
    title: str = Field(min_length=2, max_length=180)
    amount: Decimal = Field(default=0, ge=0, le=999999999999)
    currency: str = Field(default="USD", min_length=3, max_length=3, pattern="^[A-Z]{3}$")
    stage_id: uuid.UUID
    lead_id: uuid.UUID | None = None
    company_id: uuid.UUID | None = None
    contact_id: uuid.UUID | None = None
    owner_user_id: uuid.UUID | None = None
    expected_close_date: date | None = None
    notes: str | None = Field(default=None, max_length=5000)


class DealUpdate(BaseModel):
    title: str = Field(default=None, min_length=2, max_length=180)
    amount: Decimal = Field(default=None, ge=0, le=999999999999)
    currency: str = Field(default=None, min_length=3, max_length=3, pattern="^[A-Z]{3}$")
    stage_id: uuid.UUID = Field(default=None)
    lead_id: uuid.UUID | None = None
    company_id: uuid.UUID | None = None
    contact_id: uuid.UUID | None = None
    owner_user_id: uuid.UUID | None = None
    expected_close_date: date | None = None
    notes: str | None = Field(default=None, max_length=5000)


class DealRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    workspace_id: uuid.UUID
    title: str
    amount: Decimal
    currency: str
    stage_id: uuid.UUID
    lead_id: uuid.UUID | None
    company_id: uuid.UUID | None
    contact_id: uuid.UUID | None
    owner_user_id: uuid.UUID | None
    created_by_user_id: uuid.UUID
    expected_close_date: date | None
    notes: str | None
    created_at: datetime
    updated_at: datetime
