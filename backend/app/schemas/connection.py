"""Connection API schemas."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.identity import ORMModel


class ConnectionBase(BaseModel):
    """Fields shared by create and read models."""

    name: str = Field(min_length=1, max_length=200)
    engine: str = Field(pattern="^(postgres|mysql)$")
    host: str = Field(min_length=1, max_length=253)
    port: int = Field(ge=1, le=65535)
    database_name: str = Field(min_length=1, max_length=200)
    username: str = Field(min_length=1, max_length=200)
    ssl_mode: str = Field(default="require", max_length=30)

    @field_validator("host")
    @classmethod
    def _clean_host(cls, value: str) -> str:
        """Strip accidental whitespace from hostnames."""
        return value.strip()


class ConnectionCreate(ConnectionBase):
    """Create a connection. The password is encrypted before persistence."""

    password: str = Field(min_length=1, max_length=512)


class ConnectionUpdate(BaseModel):
    """Partial update of a connection."""

    name: str | None = Field(default=None, max_length=200)
    host: str | None = Field(default=None, max_length=253)
    port: int | None = Field(default=None, ge=1, le=65535)
    database_name: str | None = Field(default=None, max_length=200)
    username: str | None = Field(default=None, max_length=200)
    password: str | None = Field(default=None, max_length=512)
    ssl_mode: str | None = Field(default=None, max_length=30)
    is_active: bool | None = None


class ConnectionRead(ConnectionBase, ORMModel):
    """Connection representation; never includes credentials."""

    id: uuid.UUID
    is_active: bool
    last_tested_at: datetime | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
