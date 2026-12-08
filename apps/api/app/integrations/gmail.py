import base64
import uuid
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from urllib.parse import urlencode

import httpx
import jwt
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.gmail_connection import GmailConnection

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GMAIL_API = "https://gmail.googleapis.com/gmail/v1"


class GmailError(Exception):
    pass


class GmailDeliveryUnknown(GmailError):
    pass


def _fernet() -> Fernet:
    if not settings.gmail_token_encryption_key:
        raise GmailError("GMAIL_TOKEN_ENCRYPTION_KEY is not configured")
    try:
        return Fernet(settings.gmail_token_encryption_key.encode())
    except Exception as exc:
        raise GmailError("GMAIL_TOKEN_ENCRYPTION_KEY must be a valid Fernet key") from exc


def _encrypt(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def _decrypt(value: str) -> str:
    try:
        return _fernet().decrypt(value.encode()).decode()
    except InvalidToken as exc:
        raise GmailError("Stored Gmail token could not be decrypted; check the encryption key") from exc


def configured() -> bool:
    if not all((settings.gmail_client_id, settings.gmail_client_secret,
                settings.gmail_redirect_uri, settings.gmail_token_encryption_key)):
        return False
    try:
        _fernet()
        return True
    except GmailError:
        return False


def authorization_url(user_id: uuid.UUID, workspace_id: uuid.UUID) -> str:
    state = jwt.encode({
        "purpose": "gmail_oauth", "sub": str(user_id), "workspace_id": str(workspace_id),
        "nonce": uuid.uuid4().hex,
        "exp": datetime.now(timezone.utc) + timedelta(minutes=10),
    }, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    params = {
        "client_id": settings.gmail_client_id,
        "redirect_uri": settings.gmail_redirect_uri,
        "response_type": "code",
        "scope": settings.gmail_scopes,
        "access_type": "offline",
        "include_granted_scopes": "true",
        "prompt": "consent",
        "state": state,
    }
    return GOOGLE_AUTH_URL + "?" + urlencode(params)


def _token_request(data: dict) -> dict:
    try:
        response = httpx.post(GOOGLE_TOKEN_URL, data=data, timeout=25)
    except httpx.RequestError as exc:
        raise GmailError("Could not reach Google OAuth. Retry after checking network connectivity.") from exc
    if response.is_error:
        raise GmailError("Google OAuth token exchange failed. Check app credentials and the registered redirect URI.")
    return response.json()


def _google_userinfo(token: str) -> dict:
    try:
        response = httpx.get("https://openidconnect.googleapis.com/v1/userinfo", headers={"Authorization": f"Bearer {token}"}, timeout=20)
    except httpx.RequestError as exc:
        raise GmailError("Could not reach Google identity service. Retry after checking network connectivity.") from exc
    if response.is_error:
        raise GmailError(f"Google identity lookup failed ({response.status_code}). Check the OpenID email scopes.")
    return response.json()


def save_oauth_tokens(db: Session, workspace_id: uuid.UUID, user_id: uuid.UUID, code: str) -> GmailConnection:
    tokens = _token_request({
        "code": code, "client_id": settings.gmail_client_id,
        "client_secret": settings.gmail_client_secret, "redirect_uri": settings.gmail_redirect_uri,
        "grant_type": "authorization_code",
    })
    if not tokens.get("access_token"):
        raise GmailError("Google did not return an access token.")
    connection = db.scalar(select(GmailConnection).where(GmailConnection.workspace_id == workspace_id))
    refresh_token = tokens.get("refresh_token")
    if not refresh_token and connection is not None:
        refresh_token = _decrypt(connection.refresh_token_encrypted)
    if not refresh_token:
        raise GmailError("Google did not return an offline refresh token. Revoke KRYPTA access in Google Account settings and reconnect.")
    profile = _google_userinfo(tokens["access_token"])
    email_address = (profile.get("email") or "").strip().lower()
    if not email_address or profile.get("email_verified") is not True:
        raise GmailError("Google did not return a verified account email address.")
    if connection is None:
        connection = GmailConnection(
            workspace_id=workspace_id, email_address=email_address,
            access_token_encrypted="", refresh_token_encrypted="",
            expires_at=datetime.now(timezone.utc),
        )
        db.add(connection)
    connection.email_address = email_address
    connection.access_token_encrypted = _encrypt(tokens["access_token"])
    connection.refresh_token_encrypted = _encrypt(refresh_token)
    connection.expires_at = datetime.now(timezone.utc) + timedelta(seconds=int(tokens.get("expires_in", 3600)))
    connection.scopes = tokens.get("scope", settings.gmail_scopes)
    connection.status = "connected"
    connection.connected_by_user_id = user_id
    db.commit()
    db.refresh(connection)
    return connection


def get_access_token(db: Session, connection: GmailConnection) -> str:
    expires = connection.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if expires <= datetime.now(timezone.utc) + timedelta(minutes=3):
        refresh_token = _decrypt(connection.refresh_token_encrypted)
        try:
            tokens = _token_request({
                "client_id": settings.gmail_client_id,
                "client_secret": settings.gmail_client_secret,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            })
        except GmailError:
            connection.status = "reauthorization_required"
            db.commit()
            raise
        connection.access_token_encrypted = _encrypt(tokens["access_token"])
        connection.expires_at = datetime.now(timezone.utc) + timedelta(seconds=int(tokens.get("expires_in", 3600)))
        db.commit()
    return _decrypt(connection.access_token_encrypted)


def send_email(db: Session, connection: GmailConnection, recipient: str, subject: str, body: str) -> str:
    message = EmailMessage()
    message["To"] = recipient
    message["From"] = connection.email_address
    message["Subject"] = subject
    message.set_content(body)
    raw = base64.urlsafe_b64encode(message.as_bytes()).decode().rstrip("=")
    token = get_access_token(db, connection)
    try:
        response = httpx.post(
            f"{GMAIL_API}/users/me/messages/send",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            json={"raw": raw},
            timeout=25,
        )
    except httpx.RequestError as exc:
        raise GmailDeliveryUnknown("Gmail did not return a response. Delivery status is unknown; check Sent before retrying.") from exc
    if response.status_code == 401:
        connection.status = "reauthorization_required"
        db.commit()
    if response.is_error:
        raise GmailError(f"Gmail could not send this message ({response.status_code}). Check recipient, account limits and Gmail API access.")
    return str(response.json().get("id", ""))



def revoke_connection(connection: GmailConnection) -> None:
    """Best-effort remote revocation; callers always delete local credentials."""
    try:
        response = httpx.post(
            "https://oauth2.googleapis.com/revoke",
            params={"token": _decrypt(connection.refresh_token_encrypted)},
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            timeout=10,
        )
        if response.is_error:
            raise GmailError("Google did not confirm token revocation.")
    except (httpx.RequestError, GmailError):
        # Local credential deletion remains authoritative; admins can revoke KRYPTA in Google Account settings.
        return
