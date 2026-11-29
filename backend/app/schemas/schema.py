"""Schema introspection and data dictionary API schemas."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.identity import ORMModel


class ConnectionTestRead(BaseModel):
    """Outcome of a connection test."""

    ok: bool
    message: str
    server_version: str
    role: str
    read_only: bool


class SnapshotRead(ORMModel):
    """Snapshot metadata."""

    id: uuid.UUID
    connection_id: uuid.UUID
    captured_at: datetime


class QualityRuleRead(ORMModel):
    """Persisted declarative quality rule."""

    id: uuid.UUID
    connection_id: uuid.UUID | None
    name: str
    object_ref: str
    rule_kind: str
    config: dict[str, object]
    enabled: bool


class QualityRuleImport(BaseModel):
    """YAML document to import as quality rules."""

    yaml: str = Field(min_length=10)
    connection_id: uuid.UUID | None = None


class FindingDraftRead(BaseModel):
    """Advisory analyzer result not yet persisted as a scan finding."""

    rule_id: str
    category: str
    severity: str
    object_ref: str
    title: str
    description: str
    evidence: dict[str, object]
    recommendation: str
    suggested_sql: str | None


class DictionaryEntryRead(ORMModel):
    """One column of the data dictionary."""

    id: uuid.UUID
    schema_name: str
    table_name: str
    column_name: str
    data_type: str
    nullable: bool
    pii_kind: str | None
    stats: dict[str, object]
