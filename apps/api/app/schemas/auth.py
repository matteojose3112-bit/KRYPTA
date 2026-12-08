import uuid
from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=10, max_length=128)
    workspace_name: str = Field(min_length=2, max_length=120)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class SelectWorkspaceRequest(BaseModel):
    workspace_id: uuid.UUID


class WorkspaceSummary(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    role: str


class UserSummary(BaseModel):
    id: uuid.UUID
    email: EmailStr
    full_name: str
    email_verified: bool = False


class AuthResponse(BaseModel):
    access_token: str | None = None
    email_verified: bool = False
    verification_required: bool = False
    token_type: str = "bearer"
    user: UserSummary
    workspaces: list[WorkspaceSummary]
    active_workspace_id: uuid.UUID


class EmailRequest(BaseModel):
    email: EmailStr


class TokenRequest(BaseModel):
    token: str = Field(min_length=20, max_length=256)


class ResetPasswordRequest(TokenRequest):
    new_password: str = Field(min_length=10, max_length=128)
