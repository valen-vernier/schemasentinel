"""Authentication and identity API schemas."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class ORMModel(BaseModel):
    """Base model that allows construction from SQLAlchemy objects."""

    model_config = ConfigDict(from_attributes=True)


class RegisterRequest(BaseModel):
    """Payload for self-service registration."""

    email: EmailStr
    password: str = Field(min_length=12, max_length=72)
    full_name: str | None = Field(default=None, max_length=200)
    organization_name: str = Field(min_length=2, max_length=200)


class LoginRequest(BaseModel):
    """Payload for username/password login."""

    email: EmailStr
    password: str = Field(min_length=1, max_length=72)


class RefreshRequest(BaseModel):
    """Payload for refresh-token rotation."""

    refresh_token: str


class TokenPair(BaseModel):
    """Access and refresh tokens."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class UserRead(ORMModel):
    """Public user representation."""

    id: uuid.UUID
    email: EmailStr
    full_name: str | None
    is_active: bool
    created_at: datetime


class OrganizationRead(ORMModel):
    """Organization representation."""

    id: uuid.UUID
    name: str
    slug: str
    white_label: dict[str, object]
    created_at: datetime


class MembershipRead(ORMModel):
    """Role assignment representation."""

    role: str
    organization: OrganizationRead


class MeResponse(BaseModel):
    """Authenticated user plus memberships."""

    user: UserRead
    memberships: list[MembershipRead]
