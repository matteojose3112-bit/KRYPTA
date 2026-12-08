import re
import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.core.security import create_access_token, hash_password, verify_password
from app.db.session import get_db
from app.deps.auth import get_current_user
from app.models.membership import Membership
from app.models.pipeline_stage import PipelineStage
from app.models.user import User
from app.models.workspace import Workspace
from app.schemas.auth import AuthResponse, LoginRequest, RegisterRequest, SelectWorkspaceRequest, UserSummary, WorkspaceSummary

router = APIRouter(prefix="/auth", tags=["authentication"])
DEFAULT_STAGES = [
    ("Qualification", 0, 10, False, False),
    ("Discovery", 1, 25, False, False),
    ("Proposal", 2, 60, False, False),
    ("Negotiation", 3, 85, False, False),
    ("Won", 4, 100, True, False),
    ("Lost", 5, 0, False, True),
]


def _workspace_summaries(db: Session, user_id: uuid.UUID) -> list[WorkspaceSummary]:
    rows = db.execute(select(Workspace, Membership.role).join(Membership).where(Membership.user_id == user_id)).all()
    return [WorkspaceSummary(id=w.id, name=w.name, slug=w.slug, role=role) for w, role in rows]


def _auth_response(db: Session, user: User, workspace_id: uuid.UUID) -> AuthResponse:
    return AuthResponse(access_token=create_access_token(str(user.id), str(workspace_id)),
                        user=UserSummary(id=user.id, email=user.email, full_name=user.full_name),
                        workspaces=_workspace_summaries(db, user.id), active_workspace_id=workspace_id)


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> AuthResponse:
    email = str(payload.email).lower()
    if db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(status_code=409, detail="An account with this email already exists")
    user = User(email=email, full_name=payload.full_name.strip(), password_hash=hash_password(payload.password))
    workspace_slug = re.sub(r"[^a-z0-9]+", "-", payload.workspace_name.lower()).strip("-")[:100] or "workspace"
    workspace = Workspace(name=payload.workspace_name.strip(), slug=f"{workspace_slug}-{uuid.uuid4().hex[:8]}")
    db.add_all([user, workspace])
    db.flush()
    db.add(Membership(user_id=user.id, workspace_id=workspace.id, role="owner"))
    for name, position, probability, won, lost in DEFAULT_STAGES:
        db.add(PipelineStage(workspace_id=workspace.id, name=name, position=position,
                             probability=probability, is_won=won, is_lost=lost))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Unable to create account with those details")
    db.refresh(user)
    return _auth_response(db, user, workspace.id)


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> AuthResponse:
    user = db.scalar(select(User).where(User.email == str(payload.email).lower()))
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Email or password is incorrect")
    membership = db.scalar(select(Membership).where(Membership.user_id == user.id).order_by(Membership.created_at))
    if membership is None:
        raise HTTPException(status_code=403, detail="This account has no workspace membership")
    return _auth_response(db, user, membership.workspace_id)


@router.get("/me", response_model=UserSummary)
def me(user: User = Depends(get_current_user)) -> UserSummary:
    return UserSummary(id=user.id, email=user.email, full_name=user.full_name)


@router.post("/select-workspace", response_model=AuthResponse)
def select_workspace(payload: SelectWorkspaceRequest, user: User = Depends(get_current_user),
                     db: Session = Depends(get_db)) -> AuthResponse:
    membership = db.scalar(select(Membership).where(
        Membership.user_id == user.id, Membership.workspace_id == payload.workspace_id))
    if membership is None:
        raise HTTPException(status_code=403, detail="You do not belong to this workspace")
    return _auth_response(db, user, payload.workspace_id)
