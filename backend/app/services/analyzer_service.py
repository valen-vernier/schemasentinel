"""Run registered analyzers against a stored snapshot."""

from __future__ import annotations

import uuid
from typing import cast

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.analyzers.base import (
    SEVERITY_ORDER,
    Engine,
    FindingDraft,
    RuleSettings,
    ScanContext,
    Severity,
    get_analyzers,
)
from app.connectors.base import SchemaSnapshotData, TableStats
from app.core.errors import AppError
from app.models.governance import RuleConfig
from app.models.scan import Snapshot


class AnalyzerService:
    """Apply enabled rule plugins and organization overrides to a snapshot."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def settings(self, org_id: uuid.UUID) -> dict[str, RuleSettings]:
        """Load rule overrides for an organization."""
        rows = await self.session.scalars(select(RuleConfig).where(RuleConfig.org_id == org_id))
        result: dict[str, RuleSettings] = {}
        for row in rows.all():
            override = row.severity_override
            if override not in SEVERITY_ORDER:
                override = None
            result[row.rule_id] = RuleSettings(
                enabled=row.enabled,
                severity_override=cast(Severity | None, override),
                config=row.config,
            )
        return result

    async def analyze(self, snapshot_id: uuid.UUID, org_id: uuid.UUID) -> list[FindingDraft]:
        """Return prioritized finding drafts for one snapshot."""
        snapshot = await self.session.get(Snapshot, snapshot_id)
        if snapshot is None or snapshot.org_id != org_id:
            raise AppError(404, "snapshot_not_found", "Snapshot not found.")
        data = SchemaSnapshotData.from_json(snapshot.schema_json)
        if data.engine not in {"postgres", "mysql"}:
            raise AppError(400, "unsupported_engine", "Snapshot engine is not supported.")
        settings = await self.settings(org_id)
        table_stats = {
            table.qualified_name: TableStats(
                schema=table.schema,
                table=table.name,
                row_count=table.estimated_rows,
            )
            for table in data.tables.values()
        }
        context = ScanContext(
            engine=cast(Engine, data.engine),
            snapshot=data,
            table_stats=table_stats,
            settings=settings,
        )
        drafts: list[FindingDraft] = []
        for analyzer in get_analyzers(context.engine, settings):
            drafts.extend(analyzer.run(context))
        return sorted(drafts, key=lambda item: (SEVERITY_ORDER[item.severity], item.rule_id, item.object_ref))
