import re
import uuid
from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator

LeadStatus = Literal["new", "contacted", "qualified", "disqualified"]


def normalize_email(value: str) -> str:
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value):
        raise ValueError("Enter a valid email address")
    return value.lower()


class LeadCreate(BaseModel):
    first_name: str = Field(min_length=1, max_length=80)
    last_name: str = Field(min_length=1, max_length=80)
    email: str = Field(min_length=3, max_length=254)
    company: str | None = Field(default=None, max_length=160)
    source: str | None = Field(default=None, max_length=80)
    status: LeadStatus = "new"
    notes: str | None = Field(default=None, max_length=5000)
    assigned_to_user_id: uuid.UUID | None = None
    campaign_id: uuid.UUID | None = None
    company_id: uuid.UUID | None = None
    contact_id: uuid.UUID | None = None

    @field_validator("first_name", "last_name", "email", mode="before")
    @classmethod
    def trim_required_strings(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return normalize_email(value)


class LeadUpdate(BaseModel):
    first_name: str = Field(default=None, min_length=1, max_length=80)
    last_name: str = Field(default=None, min_length=1, max_length=80)
    email: str = Field(default=None, min_length=3, max_length=254)
    company: str | None = Field(default=None, max_length=160)
    source: str | None = Field(default=None, max_length=80)
    status: LeadStatus = Field(default=None)
    notes: str | None = Field(default=None, max_length=5000)
    assigned_to_user_id: uuid.UUID | None = None
    campaign_id: uuid.UUID | None = None
    company_id: uuid.UUID | None = None
    contact_id: uuid.UUID | None = None

    @field_validator("first_name", "last_name", "email", mode="before")
    @classmethod
    def trim_strings(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str | None) -> str | None:
        return normalize_email(value) if value is not None else value


class LeadRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    workspace_id: uuid.UUID
    created_by_user_id: uuid.UUID | None
    assigned_to_user_id: uuid.UUID | None
    campaign_id: uuid.UUID | None
    company_id: uuid.UUID | None
    contact_id: uuid.UUID | None
    first_name: str
    last_name: str
    email: str
    company: str | None
    source: str | None
    status: LeadStatus
    notes: str | None
    created_at: datetime
    updated_at: datetime
