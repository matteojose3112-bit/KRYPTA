import uuid
from pydantic import BaseModel, EmailStr, Field, field_validator
from app.schemas.auth import UserSummary


class WorkspaceCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)

    @field_validator("name")
    @classmethod
    def trim_name(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("Workspace name must contain at least two characters")
        return value


class WorkspaceRead(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    role: str


class MemberCreate(BaseModel):
    email: EmailStr
    role: str = Field(default="member", pattern="^(admin|member|viewer)$")


class MemberRoleUpdate(BaseModel):
    role: str = Field(pattern="^(admin|member|viewer)$")


class MemberRead(BaseModel):
    user: UserSummary
    role: str
