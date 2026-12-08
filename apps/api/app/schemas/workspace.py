import uuid
from pydantic import BaseModel, Field
from app.schemas.auth import UserSummary


class WorkspaceCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)


class WorkspaceRead(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    role: str


class MemberCreate(BaseModel):
    email: str
    role: str = Field(default="member", pattern="^(admin|member|viewer)$")


class MemberRoleUpdate(BaseModel):
    role: str = Field(pattern="^(admin|member|viewer)$")


class MemberRead(BaseModel):
    user: UserSummary
    role: str
