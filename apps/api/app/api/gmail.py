import uuid
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import RedirectResponse
import jwt
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.deps.auth import get_current_membership, get_current_user, require_roles
from app.integrations import gmail
from app.integrations.gmail import GmailDeliveryUnknown, GmailError
from app.models.gmail_connection import GmailConnection
from app.models.gmail_send import GmailSend
from app.models.gmail_template import GmailTemplate
from app.models.membership import Membership
from app.models.user import User
from app.services.rate_limit import enforce_rate_limit

router = APIRouter(prefix="/integrations/gmail", tags=["integrations"])


class GmailStatus(BaseModel):
    configured: bool
    connected: bool
    email_address: str | None = None
    scopes: list[str] = Field(default_factory=list)
    status: str


class GmailSendHistoryRead(BaseModel):
    model_config = {"from_attributes": True}
    id: uuid.UUID
    recipient: str
    subject: str
    provider_message_id: str | None
    status: str
    error_message: str | None
    sent_at: datetime | None
    created_at: datetime


class GmailSendRequest(BaseModel):
    to: EmailStr
    subject: str = Field(min_length=1, max_length=250)
    body: str = Field(min_length=1, max_length=20000)


class GmailTemplateCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    subject: str = Field(min_length=1, max_length=250)
    body: str = Field(min_length=1, max_length=20000)


class GmailTemplateRead(BaseModel):
    model_config = {"from_attributes": True}
    id: uuid.UUID
    name: str
    subject: str
    body_text: str
    created_at: datetime


@router.get("/status", response_model=GmailStatus)
def status(membership: Membership = Depends(get_current_membership), db: Session = Depends(get_db)):
    connection = db.scalar(select(GmailConnection).where(GmailConnection.workspace_id == membership.workspace_id))
    return GmailStatus(
        configured=gmail.configured(),
        connected=connection is not None and connection.status == "connected",
        email_address=connection.email_address if connection else None,
        scopes=connection.scopes.split() if connection and connection.scopes else [],
        status=connection.status if connection else "not_connected",
    )


@router.get("/connect")
def connect(user: User = Depends(get_current_user),
            membership: Membership = Depends(require_roles("owner", "admin"))):
    if not gmail.configured():
        raise HTTPException(status_code=503, detail="Gmail OAuth credentials and token encryption key are not configured")
    return {"authorization_url": gmail.authorization_url(user.id, membership.workspace_id)}


@router.get("/callback")
def callback(code: str | None = None, state: str | None = None, error: str | None = None,
             db: Session = Depends(get_db)):
    redirect_base = settings.web_app_url.rstrip("/") + "/"
    try:
        if not state:
            raise GmailError("OAuth state is missing")
        claims = jwt.decode(state, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
        if claims.get("purpose") != "gmail_oauth":
            raise GmailError("OAuth state is invalid")
        user_id, workspace_id = uuid.UUID(claims["sub"]), uuid.UUID(claims["workspace_id"])
        user = db.get(User, user_id)
        membership = db.scalar(select(Membership).where(
            Membership.user_id == user_id, Membership.workspace_id == workspace_id))
        if user is None or not user.is_active or membership is None or membership.role not in ("owner", "admin"):
            raise GmailError("The authorizing user no longer has access to this workspace")
        if error:
            return RedirectResponse(redirect_base + "?integration=gmail&status=denied", status_code=303)
        if not code:
            raise GmailError("Google did not return an authorization code")
        gmail.save_oauth_tokens(db, workspace_id, user_id, code)
        return RedirectResponse(redirect_base + "?integration=gmail&status=connected", status_code=303)
    except (jwt.PyJWTError, KeyError, ValueError, GmailError):
        return RedirectResponse(redirect_base + "?integration=gmail&status=error", status_code=303)


@router.get("/templates", response_model=list[GmailTemplateRead])
def templates(membership: Membership = Depends(get_current_membership), db: Session = Depends(get_db)):
    return list(db.scalars(select(GmailTemplate).where(
        GmailTemplate.workspace_id == membership.workspace_id
    ).order_by(GmailTemplate.name)).all())


@router.post("/templates", response_model=GmailTemplateRead, status_code=201)
def create_template(payload: GmailTemplateCreate, user: User = Depends(get_current_user),
    membership: Membership = Depends(require_roles("owner", "admin", "member")), db: Session = Depends(get_db)):
    template = GmailTemplate(workspace_id=membership.workspace_id, created_by_user_id=user.id,
        name=payload.name.strip(), subject=payload.subject.strip(), body_text=payload.body)
    db.add(template)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="A template with this name already exists in the workspace") from exc
    db.refresh(template)
    return template


@router.delete("/templates/{template_id}", status_code=204)
def delete_template(template_id: uuid.UUID, membership: Membership = Depends(require_roles("owner", "admin", "member")),
    db: Session = Depends(get_db)):
    template = db.scalar(select(GmailTemplate).where(
        GmailTemplate.id == template_id, GmailTemplate.workspace_id == membership.workspace_id))
    if template is None:
        raise HTTPException(status_code=404, detail="Email template not found")
    db.delete(template)
    db.commit()


@router.get("/history", response_model=list[GmailSendHistoryRead])
def history(limit: int = Query(default=25, ge=1, le=100),
            membership: Membership = Depends(get_current_membership), db: Session = Depends(get_db)):
    return list(db.scalars(select(GmailSend).where(
        GmailSend.workspace_id == membership.workspace_id
    ).order_by(GmailSend.created_at.desc()).limit(limit)).all())


@router.post("/send")
def send(payload: GmailSendRequest,
         user: User = Depends(get_current_user),
         membership: Membership = Depends(require_roles("owner", "admin", "member")),
         db: Session = Depends(get_db)):
    connection = db.scalar(select(GmailConnection).where(GmailConnection.workspace_id == membership.workspace_id))
    if connection is None or connection.status != "connected":
        raise HTTPException(status_code=409, detail="Connect Gmail before sending email")
    enforce_rate_limit(db, "gmail-send", f"{membership.workspace_id}:{user.id}", 30, timedelta(hours=1), 3600)
    record = GmailSend(
        workspace_id=membership.workspace_id, sent_by_user_id=user.id,
        recipient=str(payload.to), subject=payload.subject.strip(), status="sending",
    )
    db.add(record)
    db.commit()
    try:
        message_id = gmail.send_email(db, connection, str(payload.to), payload.subject.strip(), payload.body)
    except GmailDeliveryUnknown as exc:
        record.status = "unknown"
        record.error_message = str(exc)[:1000]
        db.commit()
        raise HTTPException(status_code=502, detail="Gmail delivery status is unknown. Check the Gmail Sent folder before retrying.") from exc
    except GmailError as exc:
        record.status = "failed"
        record.error_message = str(exc)[:1000]
        db.commit()
        raise HTTPException(status_code=502, detail="Gmail could not send this message. Check the connection and send history.") from exc
    record.status = "sent"
    record.provider_message_id = message_id or None
    record.sent_at = datetime.now(timezone.utc)
    connection.last_sent_at = record.sent_at
    db.commit()
    return {"status": "sent", "message_id": message_id, "from": connection.email_address, "send_id": str(record.id)}


@router.delete("/disconnect")
def disconnect(membership: Membership = Depends(require_roles("owner", "admin")),
               db: Session = Depends(get_db)):
    connection = db.scalar(select(GmailConnection).where(GmailConnection.workspace_id == membership.workspace_id))
    if connection is None:
        return {"status": "not_connected"}
    gmail.revoke_connection(connection)
    db.delete(connection)
    db.commit()
    return {"status": "disconnected"}
