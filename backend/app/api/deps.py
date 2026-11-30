"""Shared FastAPI dependencies for authentication, RBAC and services."""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Annotated

from arq.connections import ArqRedis, RedisSettings, create_pool
from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.crypto import get_keyring
from app.core.database import get_session
from app.core.errors import AppError
from app.core.security import decode_token
from app.models.identity import Membership, User
from app.services.connection_service import ConnectionService
from app.services.organization_service import OrganizationService

bearer_scheme = HTTPBearer(auto_error=False)
SessionDep = Annotated[AsyncSession, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]

_queue: ArqRedis | None = None


async def get_task_queue(settings: SettingsDep) -> ArqRedis:
    """Return the shared ARQ queue, creating it lazily."""
    global _queue
    if _queue is None:
        _queue = await create_pool(RedisSettings.from_dsn(settings.redis_url))
    return _queue


TaskQueueDep = Annotated[ArqRedis, Depends(get_task_queue)]


async def close_task_queue() -> None:
    """Close the shared ARQ queue when the application stops."""
    global _queue
    if _queue is not None:
        await _queue.close()
        _queue = None


@dataclass(frozen=True)
class AuthContext:
    """Authenticated user with the active organization and role."""

    user_id: str
    org_id: str
    role: str
    email: str


_ROLE_RANK = {"viewer": 0, "analyst": 1, "admin": 2}


def role_allows(actual: str, required: str) -> bool:
    """Return whether *actual* satisfies *required* in the role hierarchy."""
    return _ROLE_RANK.get(actual, -1) >= _ROLE_RANK.get(required, 99)


def _as_uuid(value: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except ValueError as exc:
        raise AppError(400, "invalid_uuid", "Invalid identifier.") from exc


async def get_auth_context(
    session: SessionDep,
    settings: SettingsDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)] = None,
    x_organization_id: Annotated[str | None, Header()] = None,
) -> AuthContext:
    """Resolve the JWT, active organization and role for the current request."""
    if credentials is None or not credentials.credentials:
        raise AppError(401, "unauthorized", "Authentication credentials were not provided.")
    claims = decode_token(credentials.credentials, settings, "access")
    user_id = str(claims["sub"])
    if x_organization_id:
        org_id = x_organization_id
        role = await OrganizationService(session).role_for(_as_uuid(org_id), _as_uuid(user_id))
    else:
        result = await session.execute(
            select(Membership).where(Membership.user_id == _as_uuid(user_id)).order_by(Membership.created_at)
        )
        membership = result.scalars().first()
        if membership is None:
            raise AppError(403, "forbidden", "The user has no organization membership.")
        org_id, role = str(membership.org_id), membership.role
    user = await session.get(User, _as_uuid(user_id))
    if user is None or not user.is_active:
        raise AppError(401, "unauthorized", "Account is not active.")
    return AuthContext(user_id=user_id, org_id=org_id, role=role, email=user.email)


AuthDep = Annotated[AuthContext, Depends(get_auth_context)]


def require_role(*roles: str) -> Callable[[AuthContext], Awaitable[None]]:
    """Build a dependency requiring at least one of *roles*."""

    async def checker(context: AuthDep) -> None:
        if not any(role_allows(context.role, required) for required in roles):
            raise AppError(403, "forbidden", "Your role does not permit this operation.")

    return checker


def connection_service(session: SessionDep, settings: SettingsDep) -> ConnectionService:
    """Provide a connection service with the configured key ring."""
    return ConnectionService(session, get_keyring(settings), settings)


ConnectionServiceDep = Annotated[ConnectionService, Depends(connection_service)]
