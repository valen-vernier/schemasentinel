"""Business logic for authentication and organization membership."""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError
from app.core.security import create_token, decode_token, hash_password, verify_password
from app.models.identity import Membership, Organization, User
from app.schemas.identity import LoginRequest, RegisterRequest, TokenPair

_SLUG_RE = re.compile(r"[^a-z0-9]+")


class AuthService:
    """Registration, login and token rotation."""

    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.session = session
        self.settings = settings

    async def register(self, payload: RegisterRequest) -> User:
        """Create a user with a personal organization and the ``admin`` role."""
        existing = await self.session.scalar(select(User).where(User.email == payload.email.lower()))
        if existing is not None:
            raise AppError(409, "email_taken", "An account with this email already exists.")
        slug = _slugify(payload.organization_name)
        if await self.session.scalar(select(Organization).where(Organization.slug == slug)):
            raise AppError(409, "slug_taken", "An organization with this slug already exists.")
        user = User(
            email=str(payload.email).lower(),
            password_hash=hash_password(payload.password),
            full_name=payload.full_name,
        )
        organization = Organization(name=payload.organization_name, slug=slug)
        self.session.add_all([user, organization])
        await self.session.flush()
        self.session.add(Membership(org_id=organization.id, user_id=user.id, role="admin"))
        await self.session.flush()
        return user

    async def authenticate(self, payload: LoginRequest) -> tuple[User, TokenPair]:
        """Verify credentials and issue a token pair."""
        user = await self.session.scalar(select(User).where(User.email == payload.email.lower()))
        if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
            raise AppError(401, "invalid_credentials", "Invalid email or password.")
        roles = await self.roles_for(user.id)
        access, _ = create_token(str(user.id), "access", self.settings, roles=roles)
        refresh, _ = create_token(str(user.id), "refresh", self.settings)
        return user, TokenPair(
            access_token=access,
            refresh_token=refresh,
            expires_in=self.settings.access_token_minutes * 60,
        )

    async def refresh(self, refresh_token: str) -> TokenPair:
        """Validate a refresh token and issue a new pair with current roles."""
        claims = decode_token(refresh_token, self.settings, "refresh")
        user_id = uuid.UUID(str(claims["sub"]))
        user = await self.session.get(User, user_id)
        if user is None or not user.is_active:
            raise AppError(401, "invalid_token", "Account is not active.")
        roles = await self.roles_for(user.id)
        access, _ = create_token(str(user.id), "access", self.settings, roles=roles)
        new_refresh, _ = create_token(str(user.id), "refresh", self.settings)
        return TokenPair(
            access_token=access,
            refresh_token=new_refresh,
            expires_in=self.settings.access_token_minutes * 60,
        )

    async def roles_for(self, user_id: uuid.UUID) -> list[str]:
        """Return the distinct roles a user holds across all organizations."""
        result = await self.session.scalars(select(Membership.role).where(Membership.user_id == user_id))
        return sorted(set(result.all()))


def _slugify(value: str) -> str:
    slug = _SLUG_RE.sub("-", value.strip().lower()).strip("-")
    return slug[:180] or "organization"


class LoginRateLimiter:
    """In-process sliding-window limiter for failed logins."""

    def __init__(self, max_attempts: int = 5, window_seconds: int = 60) -> None:
        self.max_attempts = max_attempts
        self.window = timedelta(seconds=window_seconds)
        self._attempts: dict[str, list[datetime]] = {}

    def check(self, key: str) -> None:
        """Raise when too many failed attempts occurred for *key*."""
        now = datetime.now(UTC)
        recent = [t for t in self._attempts.get(key, []) if now - t < self.window]
        self._attempts[key] = recent
        if len(recent) >= self.max_attempts:
            raise AppError(429, "too_many_attempts", "Too many failed login attempts. Try again later.")

    def record_failure(self, key: str) -> None:
        """Record a failed attempt for *key*."""
        self._attempts.setdefault(key, []).append(datetime.now(UTC))

    def clear(self, key: str) -> None:
        """Clear attempts after a successful login."""
        self._attempts.pop(key, None)


login_rate_limiter = LoginRateLimiter()
