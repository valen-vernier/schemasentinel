"""Cron-like scan scheduling with a standard-library next-run calculator."""

from __future__ import annotations

import builtins
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models.connection import Connection
from app.models.governance import Schedule
from app.schemas.governance import ScheduleCreate, ScheduleUpdate


def _field_values(field: str, maximum: int) -> set[int]:
    if field == "*":
        return set(range(maximum + 1))
    values: set[int] = set()
    for part in field.split(","):
        if part.startswith("*/"):
            step = int(part[2:])
            if step < 1:
                raise AppError(422, "invalid_cron", "Cron step must be positive.")
            values.update(range(0, maximum + 1, step))
            continue
        value = int(part)
        if value < 0 or value > maximum:
            raise AppError(422, "invalid_cron", "Cron value is out of range.")
        values.add(value)
    return values


def next_run_at(expression: str, after: datetime | None = None) -> datetime:
    """Return the first occurrence of a five-field cron expression after *after*."""
    fields = expression.split()
    if len(fields) != 5:
        raise AppError(422, "invalid_cron", "Cron expression must have five fields.")
    minutes, hours, days, months = (
        _field_values(fields[index], limit) for index, limit in enumerate((59, 23, 31, 12), 0)
    )
    candidate = (after or datetime.now(UTC)).replace(second=0, microsecond=0) + timedelta(minutes=1)
    for _ in range(60 * 24 * 366):
        if (
            candidate.minute in minutes
            and candidate.hour in hours
            and candidate.day in days
            and candidate.month in months
        ):
            return candidate
        candidate += timedelta(minutes=1)
    raise AppError(422, "invalid_cron", "Cron expression has no future occurrence.")


class SchedulerService:
    """Manage per-connection schedules and select due jobs."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list(self, org_id: uuid.UUID) -> builtins.list[Schedule]:
        """List schedules owned by an organization."""
        result = await self.session.scalars(
            select(Schedule)
            .join(Connection, Connection.id == Schedule.connection_id)
            .where(Connection.org_id == org_id)
            .order_by(Schedule.created_at)
        )
        return list(result.all())

    async def create(self, org_id: uuid.UUID, actor_id: uuid.UUID, payload: ScheduleCreate) -> Schedule:
        """Create an enabled schedule with its first run time."""
        connection = await self.session.get(Connection, payload.connection_id)
        if connection is None or connection.org_id != org_id:
            raise AppError(404, "connection_not_found", "Connection not found.")
        schedule = Schedule(
            connection_id=payload.connection_id,
            cron=payload.cron,
            enabled=True,
            next_run_at=next_run_at(payload.cron),
            alert_threshold=payload.alert_threshold,
            created_by=actor_id,
        )
        self.session.add(schedule)
        await self.session.commit()
        return schedule

    async def update(self, schedule_id: uuid.UUID, org_id: uuid.UUID, payload: ScheduleUpdate) -> Schedule:
        """Apply a partial schedule update."""
        schedule = await self.get(schedule_id, org_id)
        if payload.cron is not None:
            schedule.cron = payload.cron
            schedule.next_run_at = next_run_at(payload.cron)
        if payload.enabled is not None:
            schedule.enabled = payload.enabled
        if payload.alert_threshold is not None:
            schedule.alert_threshold = payload.alert_threshold
        await self.session.commit()
        return schedule

    async def delete(self, schedule_id: uuid.UUID, org_id: uuid.UUID) -> None:
        """Delete a schedule."""
        schedule = await self.get(schedule_id, org_id)
        await self.session.delete(schedule)
        await self.session.commit()

    async def get(self, schedule_id: uuid.UUID, org_id: uuid.UUID) -> Schedule:
        """Load a schedule owned by the organization."""
        schedule = await self.session.get(Schedule, schedule_id)
        connection = await self.session.get(Connection, schedule.connection_id) if schedule is not None else None
        if schedule is None or connection is None or connection.org_id != org_id:
            raise AppError(404, "schedule_not_found", "Schedule not found.")
        return schedule

    async def due(self, now: datetime | None = None) -> builtins.list[Schedule]:
        """Return enabled schedules whose next run is not in the future."""
        moment = now or datetime.now(UTC)
        result = await self.session.scalars(
            select(Schedule).where(Schedule.enabled.is_(True), Schedule.next_run_at <= moment)
        )
        return list(result.all())

    async def mark_run(self, schedule: Schedule) -> None:
        """Advance the next run time after enqueuing a scan."""
        schedule.next_run_at = next_run_at(schedule.cron)
        await self.session.commit()
