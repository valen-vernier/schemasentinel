"""SQLAlchemy declarative base and shared column types."""

from __future__ import annotations

from sqlalchemy import JSON
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase

JsonDict = JSON().with_variant(JSONB(), "postgresql")
"""JSON column that uses PostgreSQL JSONB in production and portable JSON elsewhere."""


class Base(DeclarativeBase):
    """Declarative base for all metadata models."""
