"""Schema introspection, snapshot persistence and data dictionary access."""

from __future__ import annotations

import re
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.analyzers.base import QualityRuleSpec
from app.connectors.base import ConnectionTest, DatabaseConnector, ExplainResult, SampleConfig, SchemaSnapshotData
from app.connectors.factory import build_spec, make_connector
from app.core.config import Settings
from app.core.errors import AppError
from app.core.net import validate_target_host
from app.models.governance import QualityRule
from app.models.scan import DataDictionaryEntry, Snapshot
from app.services.connection_service import ConnectionService

_SAFE_IDENTIFIER = re.compile(r"^[a-z_][a-z0-9_]*$")
_MAX_EXPLAIN_PLANS = 10


def _numeric_config(rule: QualityRuleSpec, key: str) -> float | None:
    value = rule.config.get(key)
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _sample_config(rule: QualityRuleSpec) -> SampleConfig | None:
    column = rule.config.get("column")
    if not isinstance(column, str):
        return None
    if rule.rule_kind == "range":
        return SampleConfig(minimum=_numeric_config(rule, "minimum"), maximum=_numeric_config(rule, "maximum"))
    if rule.rule_kind == "outliers":
        method = rule.config.get("method")
        factor = _numeric_config(rule, "factor")
        return SampleConfig(
            outlier_method=method if isinstance(method, str) else "iqr",
            outlier_factor=factor if factor is not None else 1.5,
        )
    return None


class IntrospectionService:
    """Build connectors, capture snapshots and persist column dictionaries."""

    def __init__(self, session: AsyncSession, connections: ConnectionService, settings: Settings) -> None:
        self.session = session
        self.connections = connections
        self.settings = settings

    async def connector_for(self, org_id: uuid.UUID, connection_id: uuid.UUID) -> DatabaseConnector:
        """Validate host policy and build a read-only connector."""
        connection = await self.connections.get(org_id, connection_id)
        await validate_target_host(connection.host, self.settings)
        spec = build_spec(
            engine=connection.engine,
            host=connection.host,
            port=connection.port,
            database=connection.database_name,
            username=connection.username,
            password=self.connections.password(connection),
            ssl_mode=connection.ssl_mode,
            statement_timeout_ms=self.settings.statement_timeout_ms,
            row_limit=self.settings.sample_row_limit,
        )
        return make_connector(spec)

    async def quality_rules(self, org_id: uuid.UUID, connection_id: uuid.UUID) -> tuple[QualityRuleSpec, ...]:
        """Load enabled declarative rules that apply to one connection."""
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

    async def test(self, org_id: uuid.UUID, connection_id: uuid.UUID) -> ConnectionTest:
        """Test connectivity, verify read-only role and update ``last_tested_at``."""
        connector = await self.connector_for(org_id, connection_id)
        result = await connector.test_connection()
        if not result.ok:
            return result
        await connector.verify_read_only()
        connection = await self.connections.get(org_id, connection_id)
        from datetime import UTC, datetime

        connection.last_tested_at = datetime.now(UTC)
        await self.session.flush()
        return ConnectionTest(
            ok=True,
            message="Connection successful and role is read-only.",
            server_version=result.server_version,
            role=result.role,
            read_only=True,
        )

    async def capture(self, org_id: uuid.UUID, connection_id: uuid.UUID) -> Snapshot:
        """Introspect a target and persist a JSONB snapshot plus its dictionary."""
        connector = await self.connector_for(org_id, connection_id)
        await connector.verify_read_only()
        data = await connector.introspect_schema()
        rules = await self.quality_rules(org_id, connection_id)
        await self._collect_runtime_evidence(connector, data, rules)
        snapshot = Snapshot(
            org_id=org_id,
            connection_id=connection_id,
            schema_json=data.to_json(),
        )
        self.session.add(snapshot)
        await self.session.flush()
        for table in data.tables.values():
            for column in table.columns:
                self.session.add(
                    DataDictionaryEntry(
                        snapshot_id=snapshot.id,
                        schema_name=table.schema,
                        table_name=table.name,
                        column_name=column.name,
                        data_type=column.data_type,
                        nullable=column.nullable,
                        stats={
                            "is_primary_key": column.is_primary_key,
                            "default": column.default or "",
                            "estimated_rows": table.estimated_rows,
                        },
                    )
                )
        await self.session.flush()
        return snapshot

    async def _collect_runtime_evidence(
        self, connector: DatabaseConnector, data: SchemaSnapshotData, rules: tuple[QualityRuleSpec, ...]
    ) -> None:
        """Collect bounded runtime evidence needed by later analyzers."""
        configs: dict[str, SampleConfig] = {}
        for rule in rules:
            config = _sample_config(rule)
            if config is not None:
                configs[f"{rule.object_ref}.{rule.config['column']}"] = config
        for table in data.tables.values():
            data.table_stats[table.qualified_name] = await connector.get_table_stats(table.schema, table.name)
            for column in table.columns:
                sample = await connector.sample_column(
                    table.schema,
                    table.name,
                    column.name,
                    self.settings.sample_row_limit,
                    configs.get(f"{table.qualified_name}.{column.name}"),
                )
                data.samples[f"{table.qualified_name}.{column.name}"] = sample
        for rule in rules:
            if rule.rule_kind != "orphans":
                continue
            child = str(rule.config.get("child_table", rule.object_ref))
            parent = str(rule.config.get("parent_table", ""))
            child_column = str(rule.config.get("child_column", ""))
            parent_column = str(rule.config.get("parent_column", ""))
            if not parent or not child_column or not parent_column:
                continue
            count = await connector.get_orphan_count(child, child_column, parent, parent_column)
            data.quality_evidence.setdefault(rule.object_ref, {})["orphan_count"] = count
        query_stats = await connector.get_query_stats()
        data.query_stats = query_stats.stats
        data.query_stats_available = query_stats.available
        data.query_stats_reason = query_stats.reason
        data.explain_plans = await self._collect_explain_plans(connector, data)

    async def _collect_explain_plans(
        self, connector: DatabaseConnector, data: SchemaSnapshotData
    ) -> tuple[ExplainResult, ...]:
        """Explain representative large-table reads without executing them."""
        plans: list[ExplainResult] = []
        for table in sorted(data.tables.values(), key=lambda item: item.qualified_name):
            if len(plans) >= _MAX_EXPLAIN_PLANS:
                break
            if table.estimated_rows < 1000:
                continue
            if not _SAFE_IDENTIFIER.fullmatch(table.schema) or not _SAFE_IDENTIFIER.fullmatch(table.name):
                continue
            query = f"SELECT * FROM {table.schema}.{table.name} ORDER BY 1"
            try:
                plans.append(await connector.explain(query))
            except AppError:
                continue
        return tuple(plans)

    async def snapshot_data(self, snapshot_id: uuid.UUID, org_id: uuid.UUID) -> SchemaSnapshotData:
        """Load a snapshot and verify tenant ownership."""
        snapshot = await self.session.get(Snapshot, snapshot_id)
        if snapshot is None or snapshot.org_id != org_id:
            raise AppError(404, "snapshot_not_found", "Snapshot not found.")
        return SchemaSnapshotData.from_json(snapshot.schema_json)

    async def dictionary(self, snapshot_id: uuid.UUID, org_id: uuid.UUID) -> list[DataDictionaryEntry]:
        """Return the data dictionary for a snapshot."""
        snapshot = await self.session.get(Snapshot, snapshot_id)
        if snapshot is None or snapshot.org_id != org_id:
            raise AppError(404, "snapshot_not_found", "Snapshot not found.")
        result = await self.session.scalars(
            select(DataDictionaryEntry)
            .where(DataDictionaryEntry.snapshot_id == snapshot_id)
            .order_by(
                DataDictionaryEntry.table_name,
                DataDictionaryEntry.column_name,
            )
        )
        return list(result.all())
