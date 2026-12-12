import uuid
from datetime import datetime, timezone
from collections.abc import Callable
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.auth_session import AuthSession
from app.models.membership import Membership
from app.models.user import User

bearer = HTTPBearer(auto_error=False)


def get_current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
                     db: Session = Depends(get_db)) -> User:
    unauthorized = HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required",
                                 headers={"WWW-Authenticate": "Bearer"})
    if credentials is None:
        raise unauthorized
    try:
        payload = decode_access_token(credentials.credentials)
        user_id = uuid.UUID(payload["sub"])
        session_id = uuid.UUID(payload["sid"])
    except Exception:
        raise unauthorized
    session = db.get(AuthSession, session_id)
    if (session is None or session.user_id != user_id or session.revoked_at is not None
            or session.workspace_id != uuid.UUID(payload["workspace_id"])):
        raise unauthorized
    if (session.expires_at.replace(tzinfo=session.expires_at.tzinfo or timezone.utc) <= datetime.now(timezone.utc)):
        raise unauthorized
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise unauthorized
    return user


def get_current_membership(
    credentials: HTTPAuthorizationCredentials = Depends(bearer),
    user: User = Depends(get_current_user),
    x_workspace_id: uuid.UUID | None = Header(default=None, alias="X-Workspace-ID"),
    db: Session = Depends(get_db),
) -> Membership:
    try:
        payload = decode_access_token(credentials.credentials)
        token_workspace_id = uuid.UUID(payload["workspace_id"])
        workspace_id = x_workspace_id or token_workspace_id
        if workspace_id != token_workspace_id:
            raise HTTPException(status_code=403, detail="Switch workspaces to refresh the session context")
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid workspace context")
    membership = db.scalar(select(Membership).where(
        Membership.user_id == user.id, Membership.workspace_id == workspace_id))
    if membership is None:
        raise HTTPException(status_code=403, detail="You do not belong to this workspace")
    return membership


def require_roles(*roles: str) -> Callable:
    def dependency(membership: Membership = Depends(get_current_membership)) -> Membership:
        if membership.role not in roles:
            raise HTTPException(status_code=403, detail="Your workspace role cannot perform this action")
        return membership
    return dependency
