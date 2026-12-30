from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt

from app.core.config import get_settings
from app.core.exceptions import AuthenticationError

ALGORITHM = "HS256"


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_access_token(
    user_id: str,
    email: str,
    org_id: str | None = None,
    workspace_id: str | None = None,
    role: str = "viewer",
    extra: dict[str, Any] | None = None,
) -> tuple[str, datetime]:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=settings.access_token_expire_minutes)
    payload: dict[str, Any] = {
        "sub": user_id,
        "email": email,
        "org_id": org_id,
        "workspace_id": workspace_id,
        "role": role,
        "type": "access",
        "jti": str(uuid.uuid4()),
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    if extra:
        payload.update(extra)
    token = jwt.encode(payload, settings.secret_key, algorithm=ALGORITHM)
    return token, expires_at


def create_refresh_token() -> tuple[str, str, str, datetime]:
    """Return (raw_token, token_hash, jti, expires_at)."""
    settings = get_settings()
    jti = str(uuid.uuid4())
    raw_token = f"{jti}.{secrets.token_urlsafe(48)}"
    expires_at = datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_expire_days)
    return raw_token, hash_token(raw_token), jti, expires_at


def create_reset_token() -> tuple[str, str, datetime]:
    """Return (raw_token, token_hash, expires_at)."""
    settings = get_settings()
    raw_token = secrets.token_urlsafe(40)
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=settings.reset_token_expire_minutes)
    return raw_token, hash_token(raw_token), expires_at


def decode_access_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM])
    except jwt.ExpiredSignatureError as exc:
        raise AuthenticationError("Access token expired", code="token_expired") from exc
    except jwt.InvalidTokenError as exc:
        raise AuthenticationError("Invalid access token", code="invalid_token") from exc
    if payload.get("type") != "access" or not payload.get("sub"):
        raise AuthenticationError("Invalid token type", code="invalid_token_type")
    return payload
