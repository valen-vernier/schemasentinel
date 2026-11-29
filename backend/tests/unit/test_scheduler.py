"""Tests for cron parsing and due schedule selection."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import AppError
from app.models.connection import Connection
from app.models.governance import Schedule
from app.models.identity import Organization, User
from app.services.scheduler_service import SchedulerService, next_run_at


def test_next_run_at_advances_to_next_match() -> None:
    after = datetime(2026, 1, 1, 4, 0, tzinfo=UTC)
    result = next_run_at("0 3 * * *", after)
    assert result == datetime(2026, 1, 2, 3, 0, tzinfo=UTC)


def test_next_run_at_supports_steps_and_lists() -> None:
    result = next_run_at("*/15 9 * * *", datetime(2026, 1, 1, 9, 1, tzinfo=UTC))
    assert result == datetime(2026, 1, 1, 9, 15, tzinfo=UTC)


def test_invalid_cron_is_rejected() -> None:
    with pytest.raises(AppError):
        next_run_at("* * *")


@pytest.mark.asyncio
async def test_due_schedules_are_selected(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        org = Organization(id=uuid.uuid4(), name="Org", slug="org", white_label={})
        user = User(id=uuid.uuid4(), email="o@example.com", password_hash="hash", full_name="O")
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
        due = Schedule(
            connection_id=connection.id,
            cron="* * * * *",
            enabled=True,
            next_run_at=datetime.now(UTC) - timedelta(minutes=1),
            alert_threshold=10,
        )
        future = Schedule(
            connection_id=connection.id,
            cron="* * * * *",
            enabled=True,
            next_run_at=datetime.now(UTC) + timedelta(minutes=1),
            alert_threshold=10,
        )
        session.add_all([org, user, connection, due, future])
        await session.commit()
        service = SchedulerService(session)
        found = await service.due()
    assert [item.id for item in found] == [due.id]
