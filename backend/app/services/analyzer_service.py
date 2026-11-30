"""Run registered analyzers against a stored snapshot."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from typing import cast

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.analyzers.base import (
    SEVERITY_ORDER,
    AnalysisResult,
    Analyzer,
    AnalyzerSkip,
    Engine,
    FindingDraft,
    QualityRuleSpec,
    RuleSettings,
    ScanContext,
    Severity,
    get_analyzers,
)
from app.connectors.base import SchemaSnapshotData, TableStats
from app.core.errors import AppError
from app.models.governance import QualityRule, RuleConfig
from app.models.scan import Snapshot
from app.quality.validators import build_quality_metrics

_QUERY_STATS_RULES = frozenset({"PERF001", "PERF002"})


def skipped_analyzers(context: ScanContext, analyzers: Sequence[Analyzer]) -> tuple[AnalyzerSkip, ...]:
    """Return analyzers that cannot run because query-digest evidence is unavailable."""
    if context.query_stats_available:
        return ()
    reason = context.query_stats_reason or "query_stats_unavailable"
    return tuple(
        AnalyzerSkip(
            rule_id=analyzer.rule_id,
            reason=reason,
            category=analyzer.category,
            analyzer=type(analyzer).__name__,
        )
        for analyzer in analyzers
        if analyzer.rule_id in _QUERY_STATS_RULES
    )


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

    async def quality_rules(self, org_id: uuid.UUID, connection_id: uuid.UUID) -> tuple[QualityRuleSpec, ...]:
        """Load enabled declarative rules that apply to a connection."""
        rows = await self.session.scalars(
            select(QualityRule).where(
                QualityRule.org_id == org_id,
                QualityRule.enabled.is_(True),
                (QualityRule.connection_id.is_(None)) | (QualityRule.connection_id == connection_id),
            )
        )
        return tuple(
            QualityRuleSpec(
                name=row.name,
                object_ref=row.object_ref,
                rule_kind=row.rule_kind,
                config=row.config,
                enabled=row.enabled,
            )
            for row in rows.all()
        )

    async def analyze(self, snapshot_id: uuid.UUID, org_id: uuid.UUID) -> AnalysisResult:
        """Return prioritized finding drafts and explicit analyzer skips for one snapshot."""
        snapshot = await self.session.get(Snapshot, snapshot_id)
        if snapshot is None or snapshot.org_id != org_id:
            raise AppError(404, "snapshot_not_found", "Snapshot not found.")
        data = SchemaSnapshotData.from_json(snapshot.schema_json)
        if data.engine not in {"postgres", "mysql"}:
            raise AppError(400, "unsupported_engine", "Snapshot engine is not supported.")
        settings = await self.settings(org_id)
        table_stats = {key: stats for key, stats in data.table_stats.items()} or {
            table.qualified_name: TableStats(schema=table.schema, table=table.name, row_count=table.estimated_rows)
            for table in data.tables.values()
        }
        samples = {(sample.table, sample.column): sample for sample in data.samples.values()}
        quality_rules = await self.quality_rules(org_id, snapshot.connection_id)
        context = ScanContext(
            engine=cast(Engine, data.engine),
            snapshot=data,
            table_stats=table_stats,
            samples=samples,
            query_stats=data.query_stats,
            query_stats_available=data.query_stats_available,
            query_stats_reason=data.query_stats_reason,
            explain_plans=data.explain_plans,
            quality_metrics=build_quality_metrics(quality_rules, samples, table_stats, data.quality_evidence),
            settings=settings,
            quality_rules=quality_rules,
        )
        analyzers = get_analyzers(context.engine, settings)
        skipped = skipped_analyzers(context, analyzers)
        skipped_ids = {item.rule_id for item in skipped}
        drafts: list[FindingDraft] = []
        for analyzer in analyzers:
            if analyzer.rule_id not in skipped_ids:
                drafts.extend(analyzer.run(context))
        ordered = sorted(drafts, key=lambda item: (SEVERITY_ORDER[item.severity], item.rule_id, item.object_ref))
        return AnalysisResult(findings=tuple(ordered), skipped=skipped)
