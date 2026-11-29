"""Authentication endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Request
from sqlalchemy import select

from app.api.deps import AuthDep, SessionDep, SettingsDep
from app.core.errors import AppError
from app.schemas.identity import (
    LoginRequest,
    MembershipRead,
    MeResponse,
    OrganizationRead,
    RefreshRequest,
    RegisterRequest,
    TokenPair,
    UserRead,
)
from app.services.auth_service import AuthService, login_rate_limiter

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=UserRead, status_code=201)
async def register(payload: RegisterRequest, session: SessionDep, settings: SettingsDep) -> object:
    """Register a user and create their first organization."""
    user = await AuthService(session, settings).register(payload)
    await session.commit()
    return user


@router.post("/login", response_model=TokenPair)
async def login(payload: LoginRequest, request: Request, session: SessionDep, settings: SettingsDep) -> TokenPair:
    """Authenticate and return a JWT pair."""
    client_ip = request.client.host if request.client else "unknown"
    key = f"{payload.email.lower()}|{client_ip}"
    login_rate_limiter.check(key)
    try:
        _user, tokens = await AuthService(session, settings).authenticate(payload)
    except AppError as exc:
        if exc.code == "invalid_credentials":
            login_rate_limiter.record_failure(key)
        raise
    login_rate_limiter.clear(key)
    await session.commit()
    return tokens


@router.post("/refresh", response_model=TokenPair)
async def refresh(payload: RefreshRequest, session: SessionDep, settings: SettingsDep) -> TokenPair:
    """Rotate a refresh token."""
    tokens = await AuthService(session, settings).refresh(payload.refresh_token)
    await session.commit()
    return tokens


@router.get("/me", response_model=MeResponse)
async def me(context: AuthDep, session: SessionDep) -> MeResponse:
    """Return the current user and memberships."""
    from uuid import UUID

    from app.models.identity import Membership, Organization, User

    user = await session.get(User, UUID(context.user_id))
    assert user is not None
    result = await session.execute(
        select(Membership, Organization)
        .join(Organization, Organization.id == Membership.org_id)
        .where(Membership.user_id == UUID(context.user_id))
    )
    memberships = [
        MembershipRead(
            role=membership.role,
            organization=OrganizationRead.model_validate(organization),
        )
        for membership, organization in result.all()
    ]
    return MeResponse(user=UserRead.model_validate(user), memberships=memberships)
