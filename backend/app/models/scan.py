"""Scans, snapshots, findings, scores and reporting metadata."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, JsonDict

SEVERITIES = ("critical", "high", "medium", "low")
SCAN_STATUSES = ("queued", "running", "done", "failed", "cancelled")


class Snapshot(Base):
    """JSONB snapshot of a target schema at a point in time."""

    __tablename__ = "snapshots"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    connection_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("connections.id", ondelete="CASCADE"))
    captured_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(UTC))
    schema_json: Mapped[dict[str, object]] = mapped_column(JsonDict, default=dict)


class Scan(Base):
    """One audit run against one connection."""

    __tablename__ = "scans"
    __table_args__ = (
        CheckConstraint("status IN ('queued','running','done','failed','cancelled')", name="ck_scans_status"),
        Index("ix_scans_connection_started", "connection_id", "started_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    connection_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("connections.id", ondelete="CASCADE"))
    snapshot_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("snapshots.id"), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="queued")
    stage: Mapped[str] = mapped_column(String(60), default="connecting")
    progress: Mapped[int] = mapped_column(Integer, default=0)
    score: Mapped[float | None] = mapped_column(Numeric(5, 2), nullable=True)
    error: Mapped[dict[str, object] | None] = mapped_column(JsonDict, nullable=True)
    triggered_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    started_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(UTC))
    finished_at: Mapped[datetime | None] = mapped_column(nullable=True)


class ScanAnalyzerStatus(Base):
    """An analyzer that was not evaluated for one scan, with the reason why."""

    __tablename__ = "scan_analyzer_status"
    __table_args__ = (
        CheckConstraint("status IN ('not_analyzed')", name="ck_scan_analyzer_status_status"),
        Index("ix_scan_analyzer_status_scan", "scan_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    scan_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("scans.id", ondelete="CASCADE"))
    rule_id: Mapped[str] = mapped_column(String(20))
    category: Mapped[str] = mapped_column(String(40))
    analyzer: Mapped[str] = mapped_column(String(80))
    reason: Mapped[str] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(20), default="not_analyzed")
    created_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(UTC))


class Finding(Base):
    """A prioritized rule result produced by an analyzer."""

    __tablename__ = "findings"
    __table_args__ = (
        CheckConstraint("severity IN ('critical','high','medium','low')", name="ck_findings_severity"),
        CheckConstraint("status IN ('open','ignored','resolved')", name="ck_findings_status"),
        Index("ix_findings_scan_severity", "scan_id", "severity", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    scan_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("scans.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(primary_key=True, default=lambda: datetime.now(UTC))
    rule_id: Mapped[str] = mapped_column(String(20), index=True)
    category: Mapped[str] = mapped_column(String(40))
    severity: Mapped[str] = mapped_column(String(20))
    object_ref: Mapped[str] = mapped_column(String(500))
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text)
    evidence: Mapped[dict[str, object]] = mapped_column(JsonDict, default=dict)
    recommendation: Mapped[str] = mapped_column(Text)
    suggested_sql: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="open")


class ScoreCategory(Base):
    """Per-category score contribution for a scan."""

    __tablename__ = "score_categories"

    scan_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("scans.id", ondelete="CASCADE"), primary_key=True)
    category: Mapped[str] = mapped_column(String(40), primary_key=True)
    score: Mapped[float] = mapped_column(Numeric(5, 2))
    penalty: Mapped[float] = mapped_column(Numeric(8, 2))


class DataDictionaryEntry(Base):
    """Column-level metadata and statistics from a snapshot."""

    __tablename__ = "data_dictionary"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    snapshot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("snapshots.id", ondelete="CASCADE"), index=True)
    schema_name: Mapped[str] = mapped_column(String(200))
    table_name: Mapped[str] = mapped_column(String(200))
    column_name: Mapped[str] = mapped_column(String(200))
    data_type: Mapped[str] = mapped_column(String(100))
    nullable: Mapped[bool] = mapped_column(default=True)
    pii_kind: Mapped[str | None] = mapped_column(String(40), nullable=True)
    stats: Mapped[dict[str, object]] = mapped_column(JsonDict, default=dict)


class Report(Base):
    """Generated report artifact metadata."""

    __tablename__ = "reports"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    scan_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("scans.id", ondelete="CASCADE"), index=True)
    format: Mapped[str] = mapped_column(String(10))
    storage_path: Mapped[str] = mapped_column(String(500))
    created_by: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(UTC))
