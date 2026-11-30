"""API tests for connection testing and snapshot capture with a fake connector."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from httpx import AsyncClient

from app.connectors.base import (
    ColumnInfo,
    ConnectionTest,
    DatabaseConnector,
    ExplainResult,
    QueryStatsResult,
    SampleConfig,
    SampleStats,
    SchemaSnapshotData,
    TableInfo,
    TableStats,
)
from app.services.introspection_service import IntrospectionService


class FakeConnector(DatabaseConnector):
    """Deterministic connector used to test HTTP wiring without a target DB."""

    async def test_connection(self) -> ConnectionTest:
        return ConnectionTest(True, "ok", "16.0", "demo_ro", True)

    async def verify_read_only(self) -> None:
        return None

    async def introspect_schema(self) -> SchemaSnapshotData:
        return SchemaSnapshotData(
            engine="postgres",
            database="demo",
            tables={
                "public.customers": TableInfo(
                    schema="public",
                    name="customers",
                    columns=(ColumnInfo("id", "integer", False, True), ColumnInfo("email", "text", True)),
                )
            },
        )

    async def get_table_stats(self, schema: str, table: str) -> TableStats:
        return TableStats(schema=schema, table=table, row_count=10)

    async def sample_column(
        self, schema: str, table: str, column: str, limit: int, config: SampleConfig | None = None
    ) -> SampleStats:
        return SampleStats(table=f"{schema}.{table}", column=column, sampled_rows=1)

    async def explain(self, query: str) -> ExplainResult:
        return ExplainResult("Seq Scan", ("Seq Scan",), 10)

    async def get_query_stats(self) -> QueryStatsResult:
        return QueryStatsResult()


@pytest.fixture
def fake_connector(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake(self: IntrospectionService, org_id: uuid.UUID, connection_id: uuid.UUID) -> DatabaseConnector:
        return FakeConnector(ConnectionSpecLike())

    monkeypatch.setattr(IntrospectionService, "connector_for", fake)


def ConnectionSpecLike() -> Any:
    """Minimal spec object accepted by the fake connector."""
    from app.connectors.base import ConnectionSpec

    return ConnectionSpec("postgres", "host", 5432, "demo", "demo_ro", "pw")


@pytest.mark.asyncio
async def test_connection_test_and_snapshot_endpoints(client: AsyncClient, fake_connector: None) -> None:
    registered = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "owner@example.com",
            "password": "StrongPass123!",
            "full_name": "Owner",
            "organization_name": "Demo Org",
        },
    )
    assert registered.status_code == 201
    logged_in = await client.post(
        "/api/v1/auth/login",
        json={"email": "owner@example.com", "password": "StrongPass123!"},
    )
    assert logged_in.status_code == 200
    headers = {"Authorization": f"Bearer {logged_in.json()['access_token']}"}
    me = await client.get("/api/v1/auth/me", headers=headers)
    org_id = me.json()["memberships"][0]["organization"]["id"]
    created = await client.post(
        f"/api/v1/organizations/{org_id}/connections",
        headers=headers,
        json={
            "name": "Demo",
            "engine": "postgres",
            "host": "127.0.0.1",
            "port": 5432,
            "database_name": "demo",
            "username": "demo_ro",
            "password": "pw",
        },
    )
    assert created.status_code == 201
    connection_id = created.json()["id"]
    tested = await client.post(f"/api/v1/connections/{connection_id}/test", headers=headers)
    assert tested.status_code == 200
    assert tested.json()["read_only"] is True
    snapshot = await client.post(f"/api/v1/connections/{connection_id}/snapshot", headers=headers)
    assert snapshot.status_code == 201
    snapshot_id = snapshot.json()["id"]
    dictionary = await client.get(f"/api/v1/snapshots/{snapshot_id}/dictionary", headers=headers)
    assert dictionary.status_code == 200
    assert {entry["column_name"] for entry in dictionary.json()} == {"id", "email"}
    analyzed = await client.post(f"/api/v1/snapshots/{snapshot_id}/analyze", headers=headers)
    assert analyzed.status_code == 200
    assert any(finding["rule_id"] == "DSN001" for finding in analyzed.json())
    yaml_rules = """rules:
  - name: Nulos de email
    object_ref: public.customers
    rule_kind: null_ratio
    column: email
    max_null_ratio: 0.1
"""
    imported = await client.post(
        f"/api/v1/organizations/{org_id}/quality-rules",
        headers=headers,
        json={"yaml": yaml_rules},
    )
    assert imported.status_code == 201
    assert imported.json()[0]["rule_kind"] == "null_ratio"
    listed = await client.get(f"/api/v1/organizations/{org_id}/quality-rules", headers=headers)
    assert listed.status_code == 200
    assert len(listed.json()) == 1
