"""Organization and membership endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends

from app.api.deps import AuthDep, SessionDep, require_role
from app.schemas.identity import OrganizationRead
from app.schemas.schema import QualityRuleImport, QualityRuleRead
from app.services.audit_service import record_audit
from app.services.organization_service import OrganizationService
from app.services.quality_rule_service import QualityRuleService

router = APIRouter(prefix="/organizations", tags=["organizations"])


@router.get("", response_model=list[OrganizationRead])
async def list_organizations(context: AuthDep, session: SessionDep) -> list[OrganizationRead]:
    """List the current user's organizations."""
    return await OrganizationService(session).list_for_user(uuid.UUID(context.user_id))


@router.post("", response_model=OrganizationRead, status_code=201)
async def create_organization(
    payload: dict[str, str],
    context: AuthDep,
    session: SessionDep,
    _: None = Depends(require_role("admin")),
) -> OrganizationRead:
    """Create an organization (admin only)."""
    name = payload.get("name", "").strip()
    if len(name) < 2:
        from app.core.errors import AppError

        raise AppError(422, "invalid_name", "Organization name must have at least 2 characters.")
    organization = await OrganizationService(session).create(name, uuid.UUID(context.user_id))
    await record_audit(
        session,
        org_id=organization.id,
        actor_id=uuid.UUID(context.user_id),
        action="organization.create",
        object_type="organization",
        object_id=organization.id,
    )
    await session.commit()
    return OrganizationRead.model_validate(organization)


@router.get("/{org_id}/quality-rules", response_model=list[QualityRuleRead])
async def list_quality_rules(org_id: uuid.UUID, context: AuthDep, session: SessionDep) -> list[QualityRuleRead]:
    """List declarative quality rules for an organization."""
    return await QualityRuleService(session).list_rules(org_id, uuid.UUID(context.user_id))


@router.post("/{org_id}/quality-rules", response_model=list[QualityRuleRead], status_code=201)
async def import_quality_rules(
    org_id: uuid.UUID,
    payload: QualityRuleImport,
    context: AuthDep,
    session: SessionDep,
    _: None = Depends(require_role("analyst")),
) -> list[QualityRuleRead]:
    """Import declarative quality rules from a YAML document."""
    rules = await QualityRuleService(session).import_yaml(
        org_id,
        uuid.UUID(context.user_id),
        payload.yaml,
        payload.connection_id,
    )
    await record_audit(
        session,
        org_id=org_id,
        actor_id=uuid.UUID(context.user_id),
        action="quality_rule.import",
        object_type="quality_rule",
        metadata={"count": len(rules)},
    )
    await session.commit()
    return rules


@router.delete("/{org_id}/quality-rules/{rule_id}", status_code=204)
async def delete_quality_rule(
    org_id: uuid.UUID,
    rule_id: uuid.UUID,
    context: AuthDep,
    session: SessionDep,
    _: None = Depends(require_role("analyst")),
) -> None:
    """Delete one declarative quality rule."""
    await QualityRuleService(session).delete(org_id, uuid.UUID(context.user_id), rule_id)
    await session.commit()


@router.patch("/{org_id}/members/{user_id}")
async def set_member_role(
    org_id: uuid.UUID,
    user_id: uuid.UUID,
    payload: dict[str, str],
    context: AuthDep,
    session: SessionDep,
    _: None = Depends(require_role("admin")),
) -> dict[str, str]:
    """Change a user's role in an organization."""
    membership = await OrganizationService(session).set_role(org_id, user_id, payload.get("role", ""))
    await record_audit(
        session,
        org_id=org_id,
        actor_id=uuid.UUID(context.user_id),
        action="membership.role_changed",
        object_type="membership",
        object_id=membership.id,
        metadata={"role": membership.role},
    )
    await session.commit()
    return {"role": membership.role}
