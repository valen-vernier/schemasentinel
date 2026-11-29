"""Password hashing and JWT issuance/validation."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import bcrypt
import jwt

from app.core.config import Settings
from app.core.errors import AppError


def hash_password(password: str) -> str:
    """Hash a password with bcrypt and return the encoded hash."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("ascii")


def verify_password(password: str, password_hash: str) -> bool:
    """Verify *password* against a bcrypt hash, returning ``False`` on mismatch."""
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("ascii"))
    except (ValueError, TypeError):
        return False


def _now() -> datetime:
    return datetime.now(UTC)


def create_token(
    subject: str,
    token_type: str,
    settings: Settings,
    *,
    roles: list[str] | None = None,
) -> tuple[str, str]:
    """Create a signed JWT and return ``(token, jti)``."""
    minutes = settings.access_token_minutes if token_type == "access" else settings.refresh_token_days * 24 * 60
    jti = str(uuid.uuid4())
    payload: dict[str, Any] = {
        "sub": subject,
        "type": token_type,
        "iat": _now(),
        "exp": _now() + timedelta(minutes=minutes),
        "jti": jti,
    }
    if roles is not None:
        payload["roles"] = roles
    token = jwt.encode(payload, settings.jwt_secret, algorithm="HS256")
    return token, jti


def decode_token(token: str, settings: Settings, expected_type: str) -> dict[str, Any]:
    """Decode and validate a JWT, enforcing its ``type`` claim."""
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError as exc:
        raise AppError(401, "invalid_token", "The token is invalid or expired.") from exc
    if payload.get("type") != expected_type:
        raise AppError(401, "invalid_token", "The token type is not valid for this operation.")
    if not payload.get("sub") or not payload.get("jti"):
        raise AppError(401, "invalid_token", "The token is missing required claims.")
    return payload
