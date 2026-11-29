"""Encrypted connections to target databases."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, JsonDict

ENGINES = ("postgres", "mysql")


class Connection(Base):
    """A read-only connection profile. Credentials are stored as a Fernet envelope."""

    __tablename__ = "connections"
    __table_args__ = (CheckConstraint("engine IN ('postgres','mysql')", name="ck_connections_engine"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    engine: Mapped[str] = mapped_column(String(20))
    host: Mapped[str] = mapped_column(String(253))
    port: Mapped[int] = mapped_column(Integer)
    database_name: Mapped[str] = mapped_column(String(200))
    username: Mapped[str] = mapped_column(String(200))
    secret_envelope: Mapped[dict[str, object]] = mapped_column(JsonDict)
    ssl_mode: Mapped[str] = mapped_column(String(30), default="require")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_tested_at: Mapped[datetime | None] = mapped_column(nullable=True)
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(UTC))
