import re
import uuid
from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator

def _email(value: str) -> str:
    value = value.strip().lower()
    if not re.fullmatch(r"[^\\s@]+@[^\\s@]+\\.[^\\s@]+", value):
        raise ValueError("Enter a valid email address")
    return value

class CompanyCreate(BaseModel):
    name: str = Field(min_length=2, max_length=180)
    domain: str | None = Field(default=None, max_length=253)
    industry: str | None = Field(default=None, max_length=100)
    website: str | None = Field(default=None, max_length=500)
    phone: str | None = Field(default=None, max_length=40)
    employee_count: int | None = Field(default=None, ge=0, le=100000000)
    notes: str | None = Field(default=None, max_length=5000)

    @field_validator("name", mode="before")
    @classmethod
    def trim_name(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("domain", mode="before")
    @classmethod
    def normalize_domain(cls, value):
        if not isinstance(value, str): return value
        value = value.strip().lower().removeprefix("https://").removeprefix("http://").strip("/")
        return value.removeprefix("www.") or None

class CompanyUpdate(CompanyCreate):
    name: str | None = Field(default=None, min_length=2, max_length=180)

class CompanyRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    workspace_id: uuid.UUID
    created_by_user_id: uuid.UUID | None
    name: str
    domain: str | None
    industry: str | None
    website: str | None
    phone: str | None
    employee_count: int | None
    notes: str | None
    created_at: datetime
    updated_at: datetime

class ContactCreate(BaseModel):
    first_name: str = Field(min_length=1, max_length=80)
    last_name: str = Field(min_length=1, max_length=80)
    email: str = Field(min_length=3, max_length=254)
    company_id: uuid.UUID | None = None
    phone: str | None = Field(default=None, max_length=40)
    job_title: str | None = Field(default=None, max_length=120)
    status: Literal["active", "inactive"] = "active"
    notes: str | None = Field(default=None, max_length=5000)

    @field_validator("first_name", "last_name", mode="before")
    @classmethod
    def trim_names(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str: return _email(value)

class ContactUpdate(ContactCreate):
    first_name: str | None = Field(default=None, min_length=1, max_length=80)
    last_name: str | None = Field(default=None, min_length=1, max_length=80)
    email: str | None = Field(default=None, min_length=3, max_length=254)

    @field_validator("email")
    @classmethod
    def normalize_optional_email(cls, value: str | None) -> str | None:
        return _email(value) if value is not None else value

class ContactRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    workspace_id: uuid.UUID
    company_id: uuid.UUID | None
    created_by_user_id: uuid.UUID | None
    first_name: str
    last_name: str
    email: str
    phone: str | None
    job_title: str | None
    status: Literal["active", "inactive"]
    notes: str | None
    created_at: datetime
    updated_at: datetime
