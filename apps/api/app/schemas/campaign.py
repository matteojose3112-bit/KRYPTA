import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator

CampaignStatus = Literal["draft", "active", "paused", "completed"]
CampaignChannel = Literal["paid_search", "paid_social", "organic_search", "organic_social", "email", "referral", "event", "partner", "direct", "other"]


class CampaignBase(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    channel: CampaignChannel
    source: str | None = Field(default=None, max_length=100)
    medium: str | None = Field(default=None, max_length=100)
    campaign_code: str | None = Field(default=None, max_length=120)
    content: str | None = Field(default=None, max_length=160)
    term: str | None = Field(default=None, max_length=160)
    landing_url: str | None = Field(default=None, max_length=1000)
    budget: Decimal = Field(default=Decimal("0.00"), ge=0, le=999999999999)
    spend: Decimal = Field(default=Decimal("0.00"), ge=0, le=999999999999)
    currency: str = Field(default="USD", min_length=3, max_length=3, pattern="^[A-Za-z]{3}$")
    status: CampaignStatus = "draft"
    start_date: date | None = None
    end_date: date | None = None
    notes: str | None = Field(default=None, max_length=5000)

    @field_validator("name", "source", "medium", "campaign_code", "content", "term", mode="before")
    @classmethod
    def trim_text(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value: str) -> str:
        return value.upper()

    @field_validator("end_date")
    @classmethod
    def valid_date_range(cls, value, info):
        start = info.data.get("start_date")
        if value and start and value < start:
            raise ValueError("End date cannot be before start date")
        return value


class CampaignCreate(CampaignBase):
    pass


class CampaignUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    channel: CampaignChannel | None = None
    source: str | None = Field(default=None, max_length=100)
    medium: str | None = Field(default=None, max_length=100)
    campaign_code: str | None = Field(default=None, max_length=120)
    content: str | None = Field(default=None, max_length=160)
    term: str | None = Field(default=None, max_length=160)
    landing_url: str | None = Field(default=None, max_length=1000)
    budget: Decimal | None = Field(default=None, ge=0, le=999999999999)
    spend: Decimal | None = Field(default=None, ge=0, le=999999999999)
    currency: str | None = Field(default=None, min_length=3, max_length=3, pattern="^[A-Za-z]{3}$")
    status: CampaignStatus | None = None
    start_date: date | None = None
    end_date: date | None = None
    notes: str | None = Field(default=None, max_length=5000)

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value):
        return value.upper() if value else value


class CampaignRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    workspace_id: uuid.UUID
    created_by_user_id: uuid.UUID | None
    name: str
    channel: CampaignChannel
    source: str | None
    medium: str | None
    campaign_code: str | None
    content: str | None
    term: str | None
    landing_url: str | None
    budget: Decimal
    spend: Decimal
    currency: str
    status: CampaignStatus
    start_date: date | None
    end_date: date | None
    notes: str | None
    created_at: datetime
    updated_at: datetime
