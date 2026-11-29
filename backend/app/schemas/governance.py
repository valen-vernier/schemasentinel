"""Scheduling and alerting API schemas."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.identity import ORMModel

AlertChannel = Literal["email", "webhook"]


class ScheduleCreate(BaseModel):
    """Create a recurring scan schedule."""

    connection_id: uuid.UUID
    cron: str = Field(min_length=5, max_length=100)
    alert_threshold: int = Field(default=10, ge=0, le=100)


class ScheduleUpdate(BaseModel):
    """Partial schedule update."""

    cron: str | None = Field(default=None, min_length=5, max_length=100)
    enabled: bool | None = None
    alert_threshold: int | None = Field(default=None, ge=0, le=100)


class ScheduleRead(ORMModel):
    """Persisted schedule."""

    id: uuid.UUID
    connection_id: uuid.UUID
    cron: str
    enabled: bool
    next_run_at: datetime | None
    alert_threshold: int
    created_at: datetime


class AlertCreate(BaseModel):
    """Create an alert delivery channel."""

    channel: AlertChannel
    target: str = Field(min_length=3, max_length=500)
    schedule_id: uuid.UUID | None = None


class AlertUpdate(BaseModel):
    """Partial alert update."""

    target: str | None = Field(default=None, min_length=3, max_length=500)
    enabled: bool | None = None


class AlertRead(ORMModel):
    """Persisted alert channel."""

    id: uuid.UUID
    org_id: uuid.UUID
    schedule_id: uuid.UUID | None
    channel: str
    target: str
    enabled: bool
