import uuid
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
import jwt
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.core.config import settings
from app.db.session import get_db
from app.deps.auth import get_current_membership, get_current_user, require_roles
from app.integrations import hubspot
from app.integrations.hubspot import HubSpotError
from app.models.hubspot_connection import HubSpotConnection, IntegrationSyncRun
from app.models.membership import Membership
from app.models.user import User
from app.services.job_queue import enqueue_job
from app.services.rate_limit import enforce_rate_limit

router = APIRouter(prefix="/integrations/hubspot", tags=["integrations"])


class HubSpotStatus(BaseModel):
    configured: bool
    connected: bool
    portal_id: str | None = None
    scopes: list[str] = Field(default_factory=list)
    last_sync_at: datetime | None = None
    status: str


class HubSpotSyncResult(BaseModel):
    contacts_imported: int
    deals_imported: int
    skipped: int


class SyncRunRead(BaseModel):
    id: uuid.UUID
    provider: str
    object_type: str
    status: str
    imported_count: int
    skipped_count: int
    contacts_imported: int = 0
    deals_imported: int = 0
    current_object: str | None = None
    error_message: str | None
    started_at: datetime
    completed_at: datetime | None


@router.get("/status", response_model=HubSpotStatus)
def status(membership: Membership = Depends(get_current_membership), db: Session = Depends(get_db)):
    connection = db.scalar(select(HubSpotConnection).where(
        HubSpotConnection.workspace_id == membership.workspace_id))
    return HubSpotStatus(
        configured=hubspot.configured(), connected=connection is not None and connection.status == "connected",
        portal_id=connection.portal_id if connection else None,
        scopes=connection.scopes.split() if connection and connection.scopes else [],
        last_sync_at=connection.last_sync_at if connection else None,
        status=connection.status if connection else "not_connected",
    )


@router.get("/connect")
def connect(user: User = Depends(get_current_user),
            membership: Membership = Depends(require_roles("owner", "admin"))):
    if not hubspot.configured():
        raise HTTPException(status_code=503, detail="HubSpot app credentials and token encryption key are not configured")
    return {"authorization_url": hubspot.authorization_url(user.id, membership.workspace_id)}


@router.get("/callback")
def callback(code: str | None = None, state: str | None = None, error: str | None = None,
             db: Session = Depends(get_db)):
    redirect_base = settings.web_app_url.rstrip("/") + "/"
    try:
        if not state:
            raise HubSpotError("OAuth state is missing")
        claims = jwt.decode(state, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
        if claims.get("purpose") != "hubspot_oauth":
            raise HubSpotError("OAuth state is invalid")
        user_id, workspace_id = uuid.UUID(claims["sub"]), uuid.UUID(claims["workspace_id"])
        user = db.get(User, user_id)
        membership = db.scalar(select(Membership).where(
            Membership.user_id == user_id, Membership.workspace_id == workspace_id))
        if user is None or not user.is_active or membership is None or membership.role not in ("owner", "admin"):
            raise HubSpotError("The authorizing user no longer has access to this workspace")
        if error:
            return RedirectResponse(redirect_base + "?integration=hubspot&status=denied", status_code=303)
        if not code:
            raise HubSpotError("HubSpot did not return an authorization code")
        hubspot.save_oauth_tokens(db, workspace_id, code)
        return RedirectResponse(redirect_base + "?integration=hubspot&status=connected", status_code=303)
    except (jwt.PyJWTError, KeyError, ValueError, HubSpotError):
        return RedirectResponse(redirect_base + "?integration=hubspot&status=error", status_code=303)


@router.post("/sync", response_model=SyncRunRead, status_code=202)
def sync(request: Request, user: User = Depends(get_current_user),
         membership: Membership = Depends(require_roles("owner", "admin")),
         db: Session = Depends(get_db)):
    workspace_id = membership.workspace_id
    connection = db.scalar(select(HubSpotConnection).where(HubSpotConnection.workspace_id == workspace_id))
    if connection is None or connection.status != "connected":
        raise HTTPException(status_code=409, detail="Connect HubSpot before starting a sync")
    ip = request.client.host if request.client else "unknown"
    enforce_rate_limit(db, "hubspot-sync", f"{workspace_id}:{user.id}:{ip}", 6, timedelta(hours=1), 3600)
    active = db.scalar(select(IntegrationSyncRun).where(
        IntegrationSyncRun.workspace_id == workspace_id,
        IntegrationSyncRun.provider == "hubspot",
        IntegrationSyncRun.status.in_({"queued", "running", "retrying"})).order_by(
            IntegrationSyncRun.started_at.desc()))
    if active:
        return active
    run = IntegrationSyncRun(workspace_id=workspace_id, provider="hubspot",
                             object_type="contacts+deals", status="queued")
    db.add(run)
    try:
        db.flush()
        enqueue_job(db, workspace_id, "hubspot.sync",
                    {"run_id": str(run.id), "actor_id": str(user.id)},
                    f"hubspot-sync:{workspace_id}:{run.id}")
        db.commit()
        db.refresh(run)
        return run
    except IntegrityError:
        db.rollback()
        active = db.scalar(select(IntegrationSyncRun).where(
            IntegrationSyncRun.workspace_id == workspace_id,
            IntegrationSyncRun.provider == "hubspot",
            IntegrationSyncRun.status.in_({"queued", "running", "retrying"})).order_by(
                IntegrationSyncRun.started_at.desc()))
        if active:
            return active
        raise HTTPException(status_code=409, detail="A HubSpot sync could not be queued; retry shortly")


@router.post("/sync-runs/{run_id}/retry", response_model=SyncRunRead, status_code=202)
def retry_sync(run_id: uuid.UUID, request: Request,
               user: User = Depends(get_current_user),
               membership: Membership = Depends(require_roles("owner", "admin")),
               db: Session = Depends(get_db)):
    workspace_id = membership.workspace_id
    run = db.scalar(select(IntegrationSyncRun).where(
        IntegrationSyncRun.id == run_id,
        IntegrationSyncRun.workspace_id == workspace_id,
        IntegrationSyncRun.provider == "hubspot"))
    if run is None:
        raise HTTPException(status_code=404, detail="Sync run not found")
    if run.status != "failed":
        raise HTTPException(status_code=409, detail="Only failed sync runs can be retried")
    connection = db.scalar(select(HubSpotConnection).where(HubSpotConnection.workspace_id == workspace_id))
    if connection is None or connection.status != "connected":
        raise HTTPException(status_code=409, detail="Reconnect HubSpot before retrying")
    active = db.scalar(select(IntegrationSyncRun).where(
        IntegrationSyncRun.workspace_id == workspace_id,
        IntegrationSyncRun.provider == "hubspot",
        IntegrationSyncRun.status.in_({"queued", "running", "retrying"})))
    if active:
        raise HTTPException(status_code=409, detail="Another HubSpot sync is already active")
    ip = request.client.host if request.client else "unknown"
    enforce_rate_limit(db, "hubspot-sync-retry", f"{workspace_id}:{user.id}:{ip}", 6, __import__("datetime").timedelta(hours=1), 3600)
    run.status, run.error_message, run.completed_at = "queued", None, None
    try:
        enqueue_job(db, workspace_id, "hubspot.sync",
                    {"run_id": str(run.id), "actor_id": str(user.id)},
                    f"hubspot-sync-retry:{workspace_id}:{run.id}:{uuid.uuid4()}")
        db.commit()
        db.refresh(run)
        return run
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A HubSpot sync is already active")


@router.get("/sync-runs", response_model=list[SyncRunRead])
def sync_runs(limit: int = Query(default=20, ge=1, le=100),
              membership: Membership = Depends(get_current_membership), db: Session = Depends(get_db)):
    return list(db.scalars(select(IntegrationSyncRun).where(
        IntegrationSyncRun.workspace_id == membership.workspace_id,
        IntegrationSyncRun.provider == "hubspot").order_by(
        IntegrationSyncRun.started_at.desc()).limit(limit)).all())


@router.delete("/disconnect")
def disconnect(membership: Membership = Depends(require_roles("owner", "admin")),
               db: Session = Depends(get_db)):
    connection = db.scalar(select(HubSpotConnection).where(
        HubSpotConnection.workspace_id == membership.workspace_id))
    if connection is None:
        return {"status": "not_connected"}
    try:
        refresh_token = hubspot.decrypt_token(connection.refresh_token_encrypted)
        import httpx
        httpx.post(hubspot.HUBSPOT_REVOKE_URL, data={
            "client_id": settings.hubspot_client_id,
            "client_secret": settings.hubspot_client_secret,
            "token": refresh_token,
        }, headers={"Content-Type": "application/x-www-form-urlencoded"}, timeout=15)
    except Exception:
        # Local credentials are still deleted; admins can revoke the app in HubSpot if remote revocation fails.
        pass
    db.delete(connection); db.commit()
    return {"status": "disconnected"}
