"""Encrypted connection profile CRUD."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.crypto import KeyRing
from app.core.errors import AppError
from app.models.connection import Connection
from app.schemas.connection import ConnectionCreate, ConnectionRead, ConnectionUpdate


class ConnectionService:
    """Manage read-only connection profiles without exposing credentials."""

    def __init__(self, session: AsyncSession, keyring: KeyRing, settings: Settings) -> None:
        self.session = session
        self.keyring = keyring
        self.settings = settings

    async def list(self, org_id: uuid.UUID) -> list[ConnectionRead]:
        """List non-deleted connections for an organization."""
        result = await self.session.scalars(
            select(Connection).where(Connection.org_id == org_id).order_by(Connection.name)
        )
        return [ConnectionRead.model_validate(row) for row in result.all()]

    async def get(self, org_id: uuid.UUID, connection_id: uuid.UUID) -> Connection:
        """Fetch a connection or raise a 404."""
        connection = await self.session.get(Connection, connection_id)
        if connection is None or connection.org_id != org_id:
            raise AppError(404, "connection_not_found", "Connection not found.")
        return connection

    async def create(self, org_id: uuid.UUID, actor_id: uuid.UUID, payload: ConnectionCreate) -> Connection:
        """Encrypt the password and persist a new connection."""
        connection = Connection(
            org_id=org_id,
            name=payload.name,
            engine=payload.engine,
            host=payload.host,
            port=payload.port,
            database_name=payload.database_name,
            username=payload.username,
            ssl_mode=payload.ssl_mode,
            secret_envelope=self.keyring.encrypt(payload.password),
            created_by=actor_id,
        )
        self.session.add(connection)
        await self.session.flush()
        return connection

    async def update(self, org_id: uuid.UUID, connection_id: uuid.UUID, payload: ConnectionUpdate) -> Connection:
        """Apply a partial update, re-encrypting the password when supplied."""
        connection = await self.get(org_id, connection_id)
        for field in ("name", "host", "port", "database_name", "username", "ssl_mode", "is_active"):
            value = getattr(payload, field)
            if value is not None:
                setattr(connection, field, value)
        if payload.password is not None:
            connection.secret_envelope = self.keyring.encrypt(payload.password)
        await self.session.flush()
        return connection

    async def delete(self, org_id: uuid.UUID, connection_id: uuid.UUID) -> None:
        """Remove a connection."""
        connection = await self.get(org_id, connection_id)
        await self.session.delete(connection)

    def password(self, connection: Connection) -> str:
        """Decrypt a credential for use by a connector."""
        return self.keyring.decrypt(connection.secret_envelope)
