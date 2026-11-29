"""Persistence for declarative data-quality rules imported from YAML."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models.governance import QualityRule
from app.models.identity import Membership
from app.quality.models import QualityRuleSet, load_rules_yaml
from app.schemas.schema import QualityRuleRead


class QualityRuleService:
    """Store and list organization-level quality rule definitions."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def _ensure_member(self, org_id: uuid.UUID, actor_id: uuid.UUID) -> None:
        """Reject principals that do not belong to the organization."""
        membership = await self.session.scalar(
            select(Membership).where(Membership.org_id == org_id, Membership.user_id == actor_id)
        )
        if membership is None:
            raise AppError(403, "forbidden", "User is not a member of this organization.")

    async def list_rules(self, org_id: uuid.UUID, actor_id: uuid.UUID) -> list[QualityRuleRead]:
        """List configured quality rules for an organization."""
        await self._ensure_member(org_id, actor_id)
        rows = await self.session.scalars(
            select(QualityRule).where(QualityRule.org_id == org_id).order_by(QualityRule.name)
        )
        return [QualityRuleRead.model_validate(row) for row in rows.all()]

    async def import_yaml(
        self,
        org_id: uuid.UUID,
        actor_id: uuid.UUID,
        text: str,
        connection_id: uuid.UUID | None = None,
    ) -> list[QualityRuleRead]:
        """Parse a YAML document and persist each rule as JSONB configuration."""
        await self._ensure_member(org_id, actor_id)
        parsed: QualityRuleSet = load_rules_yaml(text)
        created: list[QualityRule] = []
        for rule in parsed.rules:
            payload = rule.model_dump(mode="json")
            rule_kind = str(payload.pop("rule_kind"))
            name = str(payload.pop("name"))
            object_ref = str(payload.pop("object_ref"))
            enabled = bool(payload.pop("enabled"))
            entity = QualityRule(
                org_id=org_id,
                connection_id=connection_id,
                name=name,
                object_ref=object_ref,
                rule_kind=rule_kind,
                config=payload,
                enabled=enabled,
            )
            self.session.add(entity)
            created.append(entity)
        await self.session.flush()
        return [QualityRuleRead.model_validate(row) for row in created]

    async def delete(self, org_id: uuid.UUID, actor_id: uuid.UUID, rule_id: uuid.UUID) -> None:
        """Delete one configured quality rule."""
        await self._ensure_member(org_id, actor_id)
        rule = await self.session.get(QualityRule, rule_id)
        if rule is None or rule.org_id != org_id:
            raise AppError(404, "quality_rule_not_found", "Quality rule not found.")
        await self.session.delete(rule)
