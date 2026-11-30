"""API tests for scan orchestration, reports, trends and schema diff."""

from __future__ import annotations

import uuid

import pytest
from conftest import RecordingQueue
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.connectors.base import ColumnInfo, SchemaSnapshotData, TableInfo
from app.core.config import Settings
from app.core.crypto import get_keyring
from app.models.scan import Snapshot
from app.services.introspection_service import IntrospectionService
from app.services.scan_service import ScanService

TEST_SETTINGS = Settings(
    environment="test",
    database_url="sqlite+aiosqlite:///:memory:",
    jwt_secret="test-secret-with-at-least-thirty-two-characters",
    cors_origins="http://localhost:5173",
    target_host_allowlist="127.0.0.1",
)


def _snapshot_data() -> SchemaSnapshotData:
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


async def _register_and_connect(client: AsyncClient) -> tuple[dict[str, str], str, str]:
    registered = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "scan-owner@example.com",
            "password": "StrongPass123!",
            "full_name": "Owner",
            "organization_name": "Scan Org",
        },
    )
    assert registered.status_code == 201
    logged_in = await client.post(
        "/api/v1/auth/login",
        json={"email": "scan-owner@example.com", "password": "StrongPass123!"},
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
    return headers, org_id, created.json()["id"]


@pytest.mark.asyncio
async def test_scan_lifecycle_reports_and_trends(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    task_queue: RecordingQueue,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fake_capture(self: IntrospectionService, org_id: uuid.UUID, connection_id: uuid.UUID) -> Snapshot:
        snapshot = Snapshot(
            org_id=org_id,
            connection_id=connection_id,
            schema_json=_snapshot_data().to_json(),
        )
        self.session.add(snapshot)
        await self.session.flush()
        return snapshot

    monkeypatch.setattr(IntrospectionService, "capture", fake_capture)
    headers, _org_id, connection_id = await _register_and_connect(client)

    queued = await client.post(f"/api/v1/connections/{connection_id}/scans", headers=headers)
    assert queued.status_code == 202
    assert queued.json()["status"] == "queued"

    scan_id = uuid.UUID(queued.json()["id"])
    assert ("run_scan", (str(scan_id),)) in task_queue.jobs
    async with session_factory() as session:
        service = ScanService(session, TEST_SETTINGS, get_keyring(TEST_SETTINGS))
    await service.execute(scan_id, session_factory)

    state = await client.get(f"/api/v1/scans/{scan_id}", headers=headers)
    assert state.status_code == 200
    assert state.json()["status"] == "done"
    assert state.json()["score"] is not None

    findings = await client.get(f"/api/v1/scans/{scan_id}/findings", headers=headers)
    assert findings.status_code == 200
    assert any(item["rule_id"] == "DSN001" for item in findings.json())

    snapshots = await client.get(f"/api/v1/connections/{connection_id}/snapshots", headers=headers)
    assert snapshots.status_code == 200
    assert len(snapshots.json()) == 1

    trends = await client.get(f"/api/v1/connections/{connection_id}/trends", headers=headers)
    assert trends.status_code == 200
    assert len(trends.json()) == 1
    assert trends.json()[0]["finding_count"] == len(findings.json())

    report = await client.post(
        f"/api/v1/scans/{scan_id}/reports",
        headers=headers,
        json={"format": "html"},
    )
    assert report.status_code == 201
    downloaded = await client.get(f"/api/v1/reports/{report.json()['id']}/download", headers=headers)
    assert downloaded.status_code == 200
    assert "SchemaSentinel" in downloaded.text

    xlsx_report = await client.post(
        f"/api/v1/scans/{scan_id}/reports",
        headers=headers,
        json={"format": "xlsx"},
    )
    assert xlsx_report.status_code == 201

    pdf_report = await client.post(
        f"/api/v1/scans/{scan_id}/reports",
        headers=headers,
        json={"format": "pdf"},
    )
    assert pdf_report.status_code == 201
    pdf_download = await client.get(f"/api/v1/reports/{pdf_report.json()['id']}/download", headers=headers)
    assert pdf_download.status_code == 200
    assert pdf_download.content.startswith(b"%PDF")

    listed_reports = await client.get(f"/api/v1/scans/{scan_id}/reports", headers=headers)
    assert listed_reports.status_code == 200
    assert len(listed_reports.json()) == 3


@pytest.mark.asyncio
async def test_snapshot_diff_endpoint(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    headers, org_id, connection_id = await _register_and_connect(client)
    old_data = _snapshot_data()
    new_data = _snapshot_data()
    new_table = new_data.tables["public.customers"]
    new_data.tables["public.customers"] = TableInfo(
        schema="public",
        name="customers",
        columns=(*new_table.columns, ColumnInfo("phone", "text", True)),
    )
    async with session_factory() as session:
        old_snapshot = Snapshot(
            org_id=uuid.UUID(org_id),
            connection_id=uuid.UUID(connection_id),
            schema_json=old_data.to_json(),
        )
        new_snapshot = Snapshot(
            org_id=uuid.UUID(org_id),
            connection_id=uuid.UUID(connection_id),
            schema_json=new_data.to_json(),
        )
        session.add_all([old_snapshot, new_snapshot])
        await session.flush()
        old_id, new_id = old_snapshot.id, new_snapshot.id
        await session.commit()

    response = await client.get(
        f"/api/v1/snapshots/{new_id}/diff?against_snapshot_id={old_id}",
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json() == [
        {
            "change_type": "added",
            "object_type": "column",
            "object_ref": "public.customers.phone",
            "detail": "Column was added.",
        }
    ]
