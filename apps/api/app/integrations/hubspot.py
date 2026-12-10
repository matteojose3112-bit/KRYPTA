import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode
import httpx
import jwt
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.config import settings
from app.models.deal import Deal
from app.models.hubspot_connection import HubSpotConnection, HubSpotObjectMap

HUBSPOT_API = "https://api.hubapi.com"
HUBSPOT_TOKEN_URL = f"{HUBSPOT_API}/oauth/2026-03/token"
HUBSPOT_REVOKE_URL = f"{HUBSPOT_API}/oauth/2026-03/token/revoke"


class HubSpotError(Exception):
    pass


def configured() -> bool:
    if not (settings.hubspot_client_id and settings.hubspot_client_secret
            and settings.hubspot_redirect_uri and settings.hubspot_token_encryption_key):
        return False
    try:
        _fernet()
        return True
    except HubSpotError:
        return False


def _fernet() -> Fernet:
    if not settings.hubspot_token_encryption_key:
        raise HubSpotError("HUBSPOT_TOKEN_ENCRYPTION_KEY is not configured")
    try:
        return Fernet(settings.hubspot_token_encryption_key.encode())
    except Exception as exc:
        raise HubSpotError("HUBSPOT_TOKEN_ENCRYPTION_KEY must be a valid Fernet key") from exc


def encrypt_token(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt_token(value: str) -> str:
    try:
        return _fernet().decrypt(value.encode()).decode()
    except InvalidToken as exc:
        raise HubSpotError("Stored HubSpot token could not be decrypted; check the encryption key") from exc


def authorization_url(user_id: uuid.UUID, workspace_id: uuid.UUID) -> str:
    state = jwt.encode({
        "purpose": "hubspot_oauth", "sub": str(user_id), "workspace_id": str(workspace_id),
        "nonce": uuid.uuid4().hex, "exp": datetime.now(timezone.utc) + timedelta(minutes=10),
    }, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    params = {
        "client_id": settings.hubspot_client_id,
        "redirect_uri": settings.hubspot_redirect_uri,
        "scope": settings.hubspot_scopes,
        "state": state,
    }
    return "https://app.hubspot.com/oauth/authorize?" + urlencode(params)


def _token_request(data: dict) -> dict:
    try:
        response = httpx.post(HUBSPOT_TOKEN_URL, data=data,
                              headers={"Content-Type": "application/x-www-form-urlencoded"}, timeout=25)
    except httpx.RequestError as exc:
        raise HubSpotError("Could not reach HubSpot OAuth. Retry after checking network connectivity.") from exc
    if response.is_error:
        raise HubSpotError("HubSpot token exchange failed. Check app credentials, redirect URI and requested scopes.")
    return response.json()


def save_oauth_tokens(db: Session, workspace_id: uuid.UUID, code: str) -> HubSpotConnection:
    tokens = _token_request({
        "grant_type": "authorization_code", "client_id": settings.hubspot_client_id,
        "client_secret": settings.hubspot_client_secret, "redirect_uri": settings.hubspot_redirect_uri,
        "code": code,
    })
    connection = db.scalar(select(HubSpotConnection).where(HubSpotConnection.workspace_id == workspace_id))
    if connection is None:
        connection = HubSpotConnection(workspace_id=workspace_id,
            access_token_encrypted="", refresh_token_encrypted="", expires_at=datetime.now(timezone.utc))
        db.add(connection)
    connection.portal_id = str(tokens.get("hub_id")) if tokens.get("hub_id") else connection.portal_id
    connection.access_token_encrypted = encrypt_token(tokens["access_token"])
    connection.refresh_token_encrypted = encrypt_token(tokens["refresh_token"])
    connection.expires_at = datetime.now(timezone.utc) + timedelta(seconds=int(tokens.get("expires_in", 1800)))
    returned_scopes = tokens.get("scopes", [])
    connection.scopes = " ".join(returned_scopes) if isinstance(returned_scopes, list) else str(returned_scopes)
    connection.status = "connected"
    db.commit()
    db.refresh(connection)
    return connection


def get_access_token(db: Session, connection: HubSpotConnection) -> str:
    expires = connection.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if expires <= datetime.now(timezone.utc) + timedelta(minutes=3):
        refresh_token = decrypt_token(connection.refresh_token_encrypted)
        try:
            tokens = _token_request({
                "grant_type": "refresh_token", "client_id": settings.hubspot_client_id,
                "client_secret": settings.hubspot_client_secret, "refresh_token": refresh_token,
            })
        except HubSpotError:
            connection.status = "reauthorization_required"
            db.commit()
            raise
        connection.access_token_encrypted = encrypt_token(tokens["access_token"])
        if tokens.get("refresh_token"):
            connection.refresh_token_encrypted = encrypt_token(tokens["refresh_token"])
        connection.expires_at = datetime.now(timezone.utc) + timedelta(seconds=int(tokens.get("expires_in", 1800)))
        if tokens.get("scopes"):
            returned_scopes = tokens["scopes"]
            connection.scopes = " ".join(returned_scopes) if isinstance(returned_scopes, list) else str(returned_scopes)
        db.commit()
    return decrypt_token(connection.access_token_encrypted)


def _hubspot_get(path: str, token: str, params: dict | None = None) -> dict:
    response = httpx.get(f"{HUBSPOT_API}{path}", headers={"Authorization": f"Bearer {token}"},
                         params=params, timeout=30)
    if response.is_error:
        raise HubSpotError(f"HubSpot API request failed ({response.status_code}). Check granted scopes and portal access.")
    return response.json()


def _pages(path: str, token: str, properties: str, after: str | None = None,
           max_pages: int = 10) -> tuple[list[dict], str | None]:
    results, cursor = [], after
    for _ in range(max_pages):
        params = {"limit": 100, "properties": properties}
        if cursor:
            params["after"] = cursor
        payload = _hubspot_get(path, token, params)
        results.extend(payload.get("results", []))
        cursor = payload.get("paging", {}).get("next", {}).get("after")
        if not cursor:
            break
    return results, cursor


def _snapshot_value(value):
    """Convert mapped CRM values into stable JSON-comparable representations."""
    if isinstance(value, (uuid.UUID, date, datetime, Decimal)):
        return str(value)
    return value


def _blank(value) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _apply_synced_properties(entity, mapping: HubSpotObjectMap, incoming: dict,
                             is_new_record: bool = False) -> None:
    """Update only HubSpot-owned or blank fields; local edits permanently take ownership."""
    snapshot = dict(mapping.synced_properties or {})
    for field, incoming_value in incoming.items():
        current = _snapshot_value(getattr(entity, field))
        remote = _snapshot_value(incoming_value)
        if is_new_record:
            setattr(entity, field, incoming_value)
            snapshot[field] = remote
        elif field in snapshot:
            ownership = snapshot[field]
            if isinstance(ownership, dict) and ownership.get("_owner") == "local":
                continue
            if current == ownership:
                setattr(entity, field, incoming_value)
                snapshot[field] = remote
            else:
                # Preserve local edits, including intentional clears, across all future imports.
                snapshot[field] = {"_owner": "local"}
        elif _blank(current):
            # Legacy/unmapped local records only receive data in empty fields.
            setattr(entity, field, incoming_value)
            snapshot[field] = remote
        else:
            # A populated field on a legacy/unmapped record is locally owned.
            snapshot[field] = {"_owner": "local"}
    mapping.synced_properties = snapshot


def _upsert_contacts(db: Session, workspace_id: uuid.UUID, actor_id: uuid.UUID, token: str,
                     after: str | None) -> tuple[int, int, str | None]:
    from app.models.lead import Lead
    records, next_after = _pages("/crm/v3/objects/contacts", token,
        "firstname,lastname,email,company,hs_lead_status,createdate,hs_lastmodifieddate", after=after)
    imported, skipped = 0, 0
    for record in records:
        props = record.get("properties") or {}
        email = (props.get("email") or "").strip().lower()
        if not email:
            skipped += 1
            continue
        mapping = db.scalar(select(HubSpotObjectMap).where(
            HubSpotObjectMap.workspace_id == workspace_id, HubSpotObjectMap.object_type == "contact",
            HubSpotObjectMap.remote_id == str(record["id"])))
        lead = db.scalar(select(Lead).where(Lead.id == mapping.local_id, Lead.workspace_id == workspace_id)) if mapping else None
        if lead is None:
            lead = db.scalar(select(Lead).where(Lead.workspace_id == workspace_id, Lead.email == email))
        is_new_record = lead is None
        if is_new_record:
            lead = Lead(workspace_id=workspace_id, created_by_user_id=actor_id,
                        first_name="HubSpot", last_name="Contact", email=email, source="HubSpot", status="new")
            db.add(lead)
            db.flush()
        if mapping is None:
            mapping = HubSpotObjectMap(workspace_id=workspace_id, object_type="contact",
                remote_id=str(record["id"]), local_id=lead.id)
            db.add(mapping)
        mapping.local_id = lead.id
        incoming = {
            "first_name": (props.get("firstname") or "").strip()[:80],
            "last_name": (props.get("lastname") or "").strip()[:80],
            "email": email,
            "company": (props.get("company") or "").strip()[:160] or None,
        }
        _apply_synced_properties(lead, mapping, incoming, is_new_record=is_new_record)
        mapping.remote_updated_at = props.get("hs_lastmodifieddate")
        mapping.synced_at = datetime.now(timezone.utc)
        imported += 1
    return imported, skipped, next_after


def _upsert_deals(db: Session, workspace_id: uuid.UUID, actor_id: uuid.UUID, token: str,
                  after: str | None) -> tuple[int, int, str | None]:
    from app.models.pipeline_stage import PipelineStage
    records, next_after = _pages("/crm/v3/objects/deals", token,
        "dealname,amount,dealstage,closedate,deal_currency_code,hs_lastmodifieddate", after=after)
    pipeline = _hubspot_get("/crm/v3/pipelines/deals", token)
    remote_stages = {}
    for pipe in pipeline.get("results", []):
        for stage in pipe.get("stages", []):
            remote_stages[str(stage.get("id"))] = {
                "label": stage.get("label", ""), "probability": stage.get("metadata", {}).get("probability", "0"),
                "closed": stage.get("metadata", {}).get("isClosed", False),
            }
    local_stages = list(db.scalars(select(PipelineStage).where(
        PipelineStage.workspace_id == workspace_id).order_by(PipelineStage.position)).all())
    imported, skipped = 0, 0
    for record in records:
        props = record.get("properties") or {}
        title = (props.get("dealname") or "").strip()
        if not title:
            skipped += 1
            continue
        mapping = db.scalar(select(HubSpotObjectMap).where(
            HubSpotObjectMap.workspace_id == workspace_id, HubSpotObjectMap.object_type == "deal",
            HubSpotObjectMap.remote_id == str(record["id"])))
        deal = db.scalar(select(Deal).where(Deal.id == mapping.local_id, Deal.workspace_id == workspace_id)) if mapping else None
        is_new_record = deal is None
        remote_stage = remote_stages.get(str(props.get("dealstage")), {})
        label = remote_stage.get("label", "").lower()
        probability = float(remote_stage.get("probability") or 0)
        probability_pct = probability * 100 if 0 <= probability <= 1 else probability
        target_name = next((s.name for s in local_stages if label and (s.name.lower() in label or label in s.name.lower())), None)
        closed_value = remote_stage.get("closed", False)
        is_closed = closed_value is True or str(closed_value).lower() == "true"
        if not target_name and is_closed:
            target_name = "Won" if probability_pct >= 99.9 else "Lost"
        if not target_name:
            target_name = "Qualification" if probability_pct < 25 else "Discovery" if probability_pct < 55 else "Proposal" if probability_pct < 85 else "Negotiation"
        target = next((s for s in local_stages if s.name == target_name), None)
        if target is None:
            target = next((s for s in local_stages if s.position == 0), None)
        if target is None:
            skipped += 1
            continue
        try:
            amount = Decimal(props.get("amount") or "0")
            if amount < 0:
                amount = Decimal("0")
            if amount > Decimal("999999999999.99"):
                skipped += 1
                continue
        except (InvalidOperation, TypeError):
            amount = Decimal("0")
        close_date = None
        raw_date = props.get("closedate")
        if raw_date:
            try:
                close_date = datetime.fromtimestamp(int(raw_date) / 1000, tz=timezone.utc).date()
            except (ValueError, TypeError, OverflowError):
                try:
                    close_date = date.fromisoformat(raw_date[:10])
                except ValueError:
                    close_date = None
        currency = (props.get("deal_currency_code") or "USD").upper()
        if len(currency) != 3:
            currency = "USD"
        if is_new_record:
            deal = Deal(workspace_id=workspace_id, created_by_user_id=actor_id, title=title[:180],
                        amount=amount, currency=currency, stage_id=target.id,
                        expected_close_date=close_date, notes="Imported from HubSpot")
            db.add(deal)
            db.flush()
        if mapping is None:
            mapping = HubSpotObjectMap(workspace_id=workspace_id, object_type="deal",
                remote_id=str(record["id"]), local_id=deal.id)
            db.add(mapping)
        mapping.local_id = deal.id
        _apply_synced_properties(deal, mapping, {
            "title": title[:180],
            "amount": amount,
            "currency": currency,
            "stage_id": target.id,
            "expected_close_date": close_date,
        }, is_new_record=is_new_record)
        mapping.remote_updated_at = props.get("hs_lastmodifieddate")
        mapping.synced_at = datetime.now(timezone.utc)
        imported += 1
    return imported, skipped, next_after


def sync_workspace(db: Session, connection: HubSpotConnection, workspace_id: uuid.UUID,
                   actor_id: uuid.UUID, progress_callback=None) -> dict:
    token = get_access_token(db, connection)
    contacts_imported, contacts_skipped, connection.contacts_after = _upsert_contacts(
        db, workspace_id, actor_id, token, connection.contacts_after)
    if progress_callback:
        progress_callback("contacts", contacts_imported, contacts_skipped)
    db.commit()

    deals_imported, deals_skipped, connection.deals_after = _upsert_deals(
        db, workspace_id, actor_id, token, connection.deals_after)
    if progress_callback:
        progress_callback("deals", deals_imported, deals_skipped)
    connection.last_sync_at = datetime.now(timezone.utc)
    connection.status = "connected"
    db.commit()
    return {"contacts_imported": contacts_imported, "deals_imported": deals_imported,
            "skipped": contacts_skipped + deals_skipped}
