from datetime import datetime, timedelta, timezone
import secrets
from pwdlib import PasswordHash
import jwt
from app.core.config import settings

_password_hash = PasswordHash.recommended()

def hash_password(password: str) -> str:
    return _password_hash.hash(password)

def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _password_hash.verify(password, password_hash)
    except Exception:
        return False

def create_access_token(user_id: str, workspace_id: str, session_id: str) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode({
        "sub": user_id,
        "workspace_id": workspace_id,
        "sid": session_id,
        "jti": secrets.token_urlsafe(18),
        "exp": now + timedelta(minutes=settings.access_token_minutes),
        "iat": now,
    }, settings.jwt_secret, algorithm=settings.jwt_algorithm)

def decode_access_token(token: str) -> dict:
    return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
