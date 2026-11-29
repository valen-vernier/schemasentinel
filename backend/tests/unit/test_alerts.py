"""Tests for score-drop alert delivery."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.models.connection import Connection
from app.models.governance import Alert, AlertEvent, Schedule
from app.models.identity import Organization, User
from app.models.scan import Scan
from app.services.alert_service import AlertService

TEST_SETTINGS = Settings(
    environment="test",
    database_url="sqlite+aiosqlite:///:memory:",
    jwt_secret="test-secret-with-at-least-thirty-two-characters",
    target_host_allowlist="127.0.0.1",
)


@pytest.mark.asyncio
async def test_deliver_for_scan_records_score_drop(
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fake_deliver(
        _self: AlertService,
        _channel: str,
        _target: str,
        _payload: dict[str, object],
    ) -> tuple[str, str]:
        return "sent", "fake-delivery"

    monkeypatch.setattr(AlertService, "_deliver", fake_deliver)
    async with session_factory() as session:
        org = Organization(id=uuid.uuid4(), name="Org", slug="org", white_label={})
        user = User(id=uuid.uuid4(), email="owner@example.com", password_hash="hash")
        connection = Connection(
            id=uuid.uuid4(),
            org_id=org.id,
            name="db",
            engine="postgres",
            host="127.0.0.1",
            port=5432,
            database_name="demo",
            username="ro",
            secret_envelope={},
            created_by=user.id,
        )
        schedule = Schedule(
            id=uuid.uuid4(),
            connection_id=connection.id,
            cron="0 3 * * *",
            enabled=True,
            next_run_at=datetime.now(UTC),
            alert_threshold=10,
        )
        alert = Alert(
            id=uuid.uuid4(),
            org_id=org.id,
            schedule_id=schedule.id,
            channel="webhook",
            target="https://hooks.example.com/schema",
            enabled=True,
        )
        now = datetime.now(UTC)
        old_scan = Scan(
            id=uuid.uuid4(),
            org_id=org.id,
            connection_id=connection.id,
            status="done",
            score=90,
            started_at=now - timedelta(days=1),
        )
        new_scan = Scan(
            id=uuid.uuid4(),
            org_id=org.id,
            connection_id=connection.id,
            status="done",
            score=70,
            started_at=now,
        )
        session.add_all([org, user, connection, schedule, alert, old_scan, new_scan])
        await session.commit()

        events = await AlertService(session, TEST_SETTINGS).deliver_for_scan(new_scan)
        count = await session.scalar(select(func.count()).select_from(AlertEvent))

    assert len(events) == 1
    assert events[0].status == "sent"
    assert count == 1
