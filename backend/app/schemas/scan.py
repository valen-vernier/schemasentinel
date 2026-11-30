"""Scan, finding, trend, diff and report API schemas."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.identity import ORMModel

ReportFormat = Literal["html", "pdf", "xlsx"]


class ScanCreate(BaseModel):
    """Request to enqueue a scan for one connection."""

    connection_id: uuid.UUID


class ScanRead(ORMModel):
    """Persisted scan state."""

    id: uuid.UUID
    connection_id: uuid.UUID
    snapshot_id: uuid.UUID | None
    status: str
    stage: str
    progress: int
    score: float | None
    error: dict[str, object] | None
    started_at: datetime
    finished_at: datetime | None


class AnalyzerStatusRead(ORMModel):
    """Persisted analyzer that was not evaluated for one scan."""

    id: uuid.UUID
    scan_id: uuid.UUID
    rule_id: str
    category: str
    analyzer: str
    reason: str
    status: str
    created_at: datetime


class FindingRead(ORMModel):
    """Persisted analyzer finding."""

    id: uuid.UUID
    rule_id: str
    category: str
    severity: str
    object_ref: str
    title: str
    description: str
    evidence: dict[str, object]
    recommendation: str
    suggested_sql: str | None
    status: str
    created_at: datetime


class ScanTrendRead(ORMModel):
    """One historical score point."""

    scan_id: uuid.UUID
    started_at: datetime
    finished_at: datetime | None
    score: float | None
    finding_count: int


class SchemaChangeRead(BaseModel):
    """One structural difference between two snapshots."""

    change_type: str
    object_type: str
    object_ref: str
    detail: str


class ReportCreate(BaseModel):
    """Requested output format."""

    format: ReportFormat = Field(description="html, pdf or xlsx")


class ReportRead(ORMModel):
    """Persisted report metadata."""

    id: uuid.UUID
    scan_id: uuid.UUID
    format: str
    created_at: datetime


class ScanProgressRead(BaseModel):
    """Progress snapshot emitted by the WebSocket endpoint."""

    scan_id: uuid.UUID
    status: str
    stage: str
    progress: int
    score: float | None
    message: str
