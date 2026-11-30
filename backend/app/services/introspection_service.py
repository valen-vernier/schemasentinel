"""Schema introspection, snapshot persistence and data dictionary access."""

from __future__ import annotations

import re
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.connectors.base import ConnectionTest, DatabaseConnector, ExplainResult, SchemaSnapshotData
from app.connectors.factory import build_spec, make_connector
from app.core.config import Settings
from app.core.errors import AppError
from app.core.net import validate_target_host
from app.models.scan import DataDictionaryEntry, Snapshot
from app.services.connection_service import ConnectionService

_SAFE_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_MAX_EXPLAIN_PLANS = 10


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
        await self._collect_runtime_evidence(connector, data)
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

    async def _collect_runtime_evidence(self, connector: DatabaseConnector, data: SchemaSnapshotData) -> None:
        """Collect bounded runtime evidence needed by later analyzers."""
        for table in data.tables.values():
            data.table_stats[table.qualified_name] = await connector.get_table_stats(table.schema, table.name)
            for column in table.columns:
                sample = await connector.sample_column(
                    table.schema, table.name, column.name, self.settings.sample_row_limit
                )
                data.samples[f"{table.qualified_name}.{column.name}"] = sample
        data.query_stats = tuple(await connector.get_query_stats())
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
