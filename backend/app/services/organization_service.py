"""Organization and membership operations."""

from __future__ import annotations

import re
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models.identity import Membership, Organization
from app.schemas.identity import OrganizationRead

_SLUG_RE = re.compile(r"[^a-z0-9]+")


class OrganizationService:
    """Tenant management scoped to the current user's memberships."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_for_user(self, user_id: uuid.UUID) -> list[OrganizationRead]:
        """List organizations the user belongs to."""
        result = await self.session.execute(
            select(Organization)
            .join(Membership, Membership.org_id == Organization.id)
            .where(Membership.user_id == user_id)
            .order_by(Organization.name)
        )
        return [OrganizationRead.model_validate(row) for row in result.scalars().all()]

    async def create(self, name: str, actor_id: uuid.UUID) -> Organization:
        """Create an organization and grant ``admin`` to its creator."""
        slug = _SLUG_RE.sub("-", name.strip().lower()).strip("-")[:180] or "organization"
        if await self.session.scalar(select(Organization).where(Organization.slug == slug)):
            raise AppError(409, "slug_taken", "An organization with this slug already exists.")
        organization = Organization(name=name, slug=slug)
        self.session.add(organization)
        await self.session.flush()
        self.session.add(Membership(org_id=organization.id, user_id=actor_id, role="admin"))
        await self.session.flush()
        return organization

    async def role_for(self, org_id: uuid.UUID, user_id: uuid.UUID) -> str:
        """Return the user's role in an organization."""
        membership = await self.session.scalar(
            select(Membership).where(Membership.org_id == org_id, Membership.user_id == user_id)
        )
        if membership is None:
            raise AppError(403, "forbidden", "You do not belong to this organization.")
        return membership.role

    async def set_role(self, org_id: uuid.UUID, user_id: uuid.UUID, role: str) -> Membership:
        """Assign a role; requires an existing membership."""
        if role not in {"viewer", "analyst", "admin"}:
            raise AppError(422, "invalid_role", "Role must be viewer, analyst or admin.")
        membership = await self.session.scalar(
            select(Membership).where(Membership.org_id == org_id, Membership.user_id == user_id)
        )
        if membership is None:
            raise AppError(404, "membership_not_found", "Membership not found.")
        membership.role = role
        await self.session.flush()
        return membership
