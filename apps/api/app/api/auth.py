import hashlib
import hmac
import secrets
import re
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.email import send_auth_email
from app.core.security import create_access_token, hash_password, verify_password, decode_access_token
from app.db.session import get_db
from app.deps.auth import bearer, get_current_user
from app.models.auth_attempt import AuthAttempt
from app.models.auth_session import AuthSession
from app.models.auth_token import AuthToken
from app.models.membership import Membership
from app.models.pipeline_stage import PipelineStage
from app.models.user import User
from app.models.workspace import Workspace
from app.services.rate_limit import enforce_rate_limit
from app.schemas.auth import (AuthResponse, EmailRequest, LoginRequest, RegisterRequest, ResetPasswordRequest,
                              SelectWorkspaceRequest, TokenRequest, UserSummary, WorkspaceSummary)

router = APIRouter(prefix="/auth", tags=["authentication"])
DEFAULT_STAGES = [
    ("Qualification", 0, 10, False, False),
    ("Discovery", 1, 25, False, False),
    ("Proposal", 2, 60, False, False),
    ("Negotiation", 3, 85, False, False),
    ("Won", 4, 100, True, False),
    ("Lost", 5, 0, False, True),
]
LOGIN_WINDOW = timedelta(minutes=15)
LOGIN_LIMIT = 5
REFRESH_COOKIE = "krypta_refresh"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _bucket(value: str) -> str:
    return hmac.new(settings.jwt_secret.encode(), value.encode(), hashlib.sha256).hexdigest()


def _workspace_summaries(db: Session, user_id: uuid.UUID) -> list[WorkspaceSummary]:
    rows = db.execute(select(Workspace, Membership.role).join(Membership).where(Membership.user_id == user_id)).all()
    return [WorkspaceSummary(id=w.id, name=w.name, slug=w.slug, role=role) for w, role in rows]


def _set_refresh_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=REFRESH_COOKIE,
        value=token,
        httponly=True,
        secure=settings.app_env.lower() == "production",
        samesite="none" if settings.app_env.lower() == "production" else "lax",
        max_age=settings.refresh_token_days * 86400,
        path="/api/v1/auth",
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(key=REFRESH_COOKIE, path="/api/v1/auth",
                           secure=settings.app_env.lower() == "production", httponly=True,
                           samesite="none" if settings.app_env.lower() == "production" else "lax")


def _validate_browser_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    if origin and origin.rstrip("/") not in {item.rstrip("/") for item in settings.allowed_origins}:
        raise HTTPException(status_code=403, detail="Untrusted browser origin")


def _create_session(db: Session, user: User, workspace_id: uuid.UUID, response: Response) -> AuthResponse:
    refresh = secrets.token_urlsafe(48)
    session = AuthSession(
        user_id=user.id,
        workspace_id=workspace_id,
        refresh_token_hash=_digest(refresh),
        expires_at=_now() + timedelta(days=settings.refresh_token_days),
    )
    db.add(session)
    db.flush()
    token = create_access_token(str(user.id), str(workspace_id), str(session.id))
    _set_refresh_cookie(response, refresh)
    return AuthResponse(
        access_token=token,
        user=UserSummary(id=user.id, email=user.email, full_name=user.full_name, email_verified=user.email_verified),
        workspaces=_workspace_summaries(db, user.id),
        active_workspace_id=workspace_id,
        email_verified=user.email_verified,
        verification_required=settings.require_email_verification,
    )


def _issue_action_token(db: Session, user: User, purpose: str, lifetime: timedelta) -> str:
    db.execute(delete(AuthToken).where(AuthToken.user_id == user.id, AuthToken.purpose == purpose,
                                       AuthToken.used_at.is_(None)))
    raw = secrets.token_urlsafe(40)
    db.add(AuthToken(user_id=user.id, purpose=purpose, token_hash=_digest(raw), expires_at=_now() + lifetime))
    db.flush()
    return raw


def _send_action(user: User, purpose: str, raw: str) -> None:
    action = "verify" if purpose == "email_verification" else "reset-password"
    label = "verify your email address" if purpose == "email_verification" else "reset your password"
    subject = "Verify your KRYPTA email" if purpose == "email_verification" else "Reset your KRYPTA password"
    url = f"{settings.web_app_url.rstrip('/')}/?auth={action}&token={raw}"
    send_auth_email(user.email, subject, url, label)


def _check_login_limit(db: Session, email: str, ip: str) -> tuple[str, str]:
    now = _now()
    keys = (_bucket(f"login:{ip}:{email}"), _bucket(f"login-ip:{ip}"))
    for key in keys:
        count = db.scalar(select(func.count(AuthAttempt.id)).where(
            AuthAttempt.bucket_key == key, AuthAttempt.attempted_at >= now - LOGIN_WINDOW
        )) or 0
        if count >= LOGIN_LIMIT:
            raise HTTPException(status_code=429, detail="Too many sign-in attempts. Try again in 15 minutes.",
                                headers={"Retry-After": "900"})
    return keys


def _record_login_failure(db: Session, keys: tuple[str, str]) -> None:
    now = _now()
    db.add_all([AuthAttempt(bucket_key=key, attempted_at=now) for key in keys])
    db.execute(delete(AuthAttempt).where(AuthAttempt.attempted_at < now - timedelta(days=2)))
    db.commit()


def _record_action_attempt(db: Session, purpose: str, email: str, ip: str) -> None:
    now = _now()
    keys = (_bucket(f"{purpose}:{ip}:{email}"), _bucket(f"{purpose}-ip:{ip}"))
    for key in keys:
        count = db.scalar(select(func.count(AuthAttempt.id)).where(
            AuthAttempt.bucket_key == key, AuthAttempt.attempted_at >= now - timedelta(hours=1)
        )) or 0
        if count >= 3:
            raise HTTPException(status_code=429, detail="Too many requests. Try again in one hour.",
                                headers={"Retry-After": "3600"})
    db.add_all([AuthAttempt(bucket_key=key, attempted_at=now) for key in keys])
    db.commit()


def _revoke_session(db: Session, session_id: uuid.UUID, user_id: uuid.UUID) -> None:
    session = db.scalar(select(AuthSession).where(AuthSession.id == session_id, AuthSession.user_id == user_id))
    if session and session.revoked_at is None:
        session.revoked_at = _now()
        db.commit()


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, request: Request, response: Response, db: Session = Depends(get_db)) -> AuthResponse:
    ip = request.client.host if request.client else "unknown"
    enforce_rate_limit(db, "registration", ip, 20, timedelta(hours=1), 3600)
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
    raw = _issue_action_token(db, user, "email_verification", timedelta(hours=24))
    try:
        _send_action(user, "email_verification", raw)
        if settings.require_email_verification:
            db.commit()
            db.refresh(user)
            return AuthResponse(
                access_token=None,
                user=UserSummary(id=user.id, email=user.email, full_name=user.full_name, email_verified=False),
                workspaces=_workspace_summaries(db, user.id),
                active_workspace_id=workspace.id,
                email_verified=False,
                verification_required=True,
            )
        result = _create_session(db, user, workspace.id, response)
        db.commit()
        db.refresh(user)
        return result
    except Exception:
        db.rollback()
        raise HTTPException(status_code=503, detail="Account setup email could not be sent. Please try again later.")


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)) -> AuthResponse:
    email = str(payload.email).lower()
    ip = request.client.host if request.client else "unknown"
    keys = _check_login_limit(db, email, ip)
    user = db.scalar(select(User).where(User.email == email))
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        _record_login_failure(db, keys)
        raise HTTPException(status_code=401, detail="Email or password is incorrect")
    if settings.require_email_verification and not user.email_verified:
        raise HTTPException(status_code=403, detail="Verify your email address before signing in.")
    db.execute(delete(AuthAttempt).where(AuthAttempt.bucket_key.in_(keys)))
    membership = db.scalar(select(Membership).where(Membership.user_id == user.id).order_by(Membership.created_at))
    if membership is None:
        raise HTTPException(status_code=403, detail="This account has no workspace membership")
    result = _create_session(db, user, membership.workspace_id, response)
    db.commit()
    return result


@router.post("/refresh", response_model=AuthResponse)
def refresh(request: Request, response: Response, krypta_refresh: str | None = Cookie(default=None, alias=REFRESH_COOKIE),
            db: Session = Depends(get_db)) -> AuthResponse:
    _validate_browser_origin(request)
    if not krypta_refresh:
        raise HTTPException(status_code=401, detail="Refresh session required")
    session = db.scalar(select(AuthSession).where(AuthSession.refresh_token_hash == _digest(krypta_refresh)).with_for_update())
    now = _now()
    if session is None or session.revoked_at is not None or _utc(session.expires_at) <= now:
        _clear_refresh_cookie(response)
        raise HTTPException(status_code=401, detail="Refresh session expired or revoked")
    user = db.get(User, session.user_id)
    membership = db.scalar(select(Membership).where(
        Membership.user_id == session.user_id, Membership.workspace_id == session.workspace_id))
    if user is None or not user.is_active or membership is None:
        session.revoked_at = now
        db.commit()
        _clear_refresh_cookie(response)
        raise HTTPException(status_code=401, detail="Session is no longer valid")
    rotated = secrets.token_urlsafe(48)
    session.refresh_token_hash = _digest(rotated)
    session.last_used_at = now
    session.expires_at = now + timedelta(days=settings.refresh_token_days)
    token = create_access_token(str(user.id), str(session.workspace_id), str(session.id))
    _set_refresh_cookie(response, rotated)
    db.commit()
    return AuthResponse(
        access_token=token, user=UserSummary(id=user.id, email=user.email, full_name=user.full_name,
                                             email_verified=user.email_verified),
        workspaces=_workspace_summaries(db, user.id), active_workspace_id=session.workspace_id,
        email_verified=user.email_verified, verification_required=settings.require_email_verification,
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, response: Response, krypta_refresh: str | None = Cookie(default=None, alias=REFRESH_COOKIE),
           db: Session = Depends(get_db)) -> Response:
    _validate_browser_origin(request)
    if krypta_refresh:
        session = db.scalar(select(AuthSession).where(AuthSession.refresh_token_hash == _digest(krypta_refresh)))
        if session and session.revoked_at is None:
            session.revoked_at = _now()
            db.commit()
    _clear_refresh_cookie(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.post("/logout-all", status_code=status.HTTP_204_NO_CONTENT)
def logout_all(response: Response, user: User = Depends(get_current_user),
               db: Session = Depends(get_db)) -> Response:
    sessions = db.scalars(select(AuthSession).where(AuthSession.user_id == user.id,
                                                     AuthSession.revoked_at.is_(None))).all()
    now = _now()
    for session in sessions:
        session.revoked_at = now
    db.commit()
    _clear_refresh_cookie(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/sessions")
def list_sessions(user: User = Depends(get_current_user),
                 credentials=Depends(bearer),
                 db: Session = Depends(get_db)) -> list[dict]:
    try:
        current_id = decode_access_token(credentials.credentials)["sid"]
    except Exception:
        current_id = None
    rows = db.scalars(select(AuthSession).where(AuthSession.user_id == user.id,
                                                AuthSession.revoked_at.is_(None),
                                                AuthSession.expires_at > _now())
                      .order_by(AuthSession.created_at.desc())).all()
    return [{"id": str(row.id), "created_at": row.created_at.isoformat(),
             "last_used_at": row.last_used_at.isoformat() if row.last_used_at else None,
             "current": str(row.id) == current_id} for row in rows]


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_session(session_id: uuid.UUID, response: Response, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)) -> Response:
    _revoke_session(db, session_id, user.id)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.post("/forgot-password", status_code=status.HTTP_202_ACCEPTED)
def forgot_password(payload: EmailRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    email = str(payload.email).strip().lower()
    _record_action_attempt(db, "password-reset", email, request.client.host if request.client else "unknown")
    user = db.scalar(select(User).where(User.email == email)) if email else None
    if user and user.is_active:
        raw = _issue_action_token(db, user, "password_reset", timedelta(minutes=30))
        try:
            _send_action(user, "password_reset", raw)
            db.commit()
        except Exception:
            db.rollback()
    return {"message": "If an account matches that email, recovery instructions will be sent."}


@router.post("/reset-password")
def reset_password(payload: ResetPasswordRequest, response: Response, db: Session = Depends(get_db)) -> dict:
    raw = payload.token
    password = payload.new_password
    if len(password) < 10 or len(password) > 128:
        raise HTTPException(status_code=422, detail="Password must be between 10 and 128 characters")
    token = db.scalar(select(AuthToken).where(AuthToken.token_hash == _digest(raw),
                                              AuthToken.purpose == "password_reset",
                                              AuthToken.used_at.is_(None)).with_for_update())
    if token is None or _utc(token.expires_at) <= _now():
        raise HTTPException(status_code=400, detail="This password reset link is invalid or expired")
    user = db.get(User, token.user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=400, detail="This password reset link is invalid or expired")
    token.used_at = _now()
    user.password_hash = hash_password(password)
    for session in db.scalars(select(AuthSession).where(AuthSession.user_id == user.id,
                                                          AuthSession.revoked_at.is_(None))).all():
        session.revoked_at = _now()
    db.commit()
    _clear_refresh_cookie(response)
    return {"message": "Password updated. Sign in with your new password."}


@router.post("/verify-email")
def verify_email(payload: TokenRequest, db: Session = Depends(get_db)) -> dict:
    raw = payload.token
    token = db.scalar(select(AuthToken).where(AuthToken.token_hash == _digest(raw),
                                              AuthToken.purpose == "email_verification",
                                              AuthToken.used_at.is_(None)).with_for_update())
    if token is None or _utc(token.expires_at) <= _now():
        raise HTTPException(status_code=400, detail="This verification link is invalid or expired")
    user = db.get(User, token.user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=400, detail="This verification link is invalid or expired")
    token.used_at = _now()
    user.email_verified = True
    db.commit()
    return {"message": "Email verified. You can now sign in."}


@router.post("/resend-verification", status_code=status.HTTP_202_ACCEPTED)
def resend_verification(payload: EmailRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    email = str(payload.email).strip().lower()
    _record_action_attempt(db, "email-verification", email, request.client.host if request.client else "unknown")
    user = db.scalar(select(User).where(User.email == email)) if email else None
    if user and user.is_active and not user.email_verified:
        raw = _issue_action_token(db, user, "email_verification", timedelta(hours=24))
        try:
            _send_action(user, "email_verification", raw)
            db.commit()
        except Exception:
            db.rollback()
    return {"message": "If verification is needed, a new email will be sent."}


@router.get("/me", response_model=UserSummary)
def me(user: User = Depends(get_current_user)) -> UserSummary:
    return UserSummary(id=user.id, email=user.email, full_name=user.full_name, email_verified=user.email_verified)


@router.post("/select-workspace", response_model=AuthResponse)
def select_workspace(payload: SelectWorkspaceRequest, response: Response,
                     user: User = Depends(get_current_user),
                     credentials=Depends(bearer),
                     db: Session = Depends(get_db)) -> AuthResponse:
    membership = db.scalar(select(Membership).where(
        Membership.user_id == user.id, Membership.workspace_id == payload.workspace_id))
    if membership is None:
        raise HTTPException(status_code=403, detail="You do not belong to this workspace")
    # Workspace changes invalidate the previous refresh session and issue a new workspace-bound one.
    try:
        old_session_id = uuid.UUID(decode_access_token(credentials.credentials)["sid"])
        _revoke_session(db, old_session_id, user.id)
    except Exception:
        raise HTTPException(status_code=401, detail="Authentication required")
    result = _create_session(db, user, payload.workspace_id, response)
    db.commit()
    return result
