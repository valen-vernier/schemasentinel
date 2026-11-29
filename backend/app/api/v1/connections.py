"""Connection CRUD endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Response

from app.api.deps import (
    AuthDep,
    ConnectionServiceDep,
    SessionDep,
    require_role,
)
from app.core.errors import AppError
from app.schemas.connection import ConnectionCreate, ConnectionRead, ConnectionUpdate
from app.services.audit_service import record_audit

router = APIRouter(tags=["connections"])


@router.get("/organizations/{org_id}/connections", response_model=list[ConnectionRead])
async def list_connections(org_id: uuid.UUID, context: AuthDep, service: ConnectionServiceDep) -> list[ConnectionRead]:
    """List connections in an organization."""
    if str(org_id) != context.org_id:
        raise AppError(403, "forbidden", "Organization mismatch.")
    return await service.list(org_id)


@router.post("/organizations/{org_id}/connections", response_model=ConnectionRead, status_code=201)
async def create_connection(
    org_id: uuid.UUID,
    payload: ConnectionCreate,
    context: AuthDep,
    service: ConnectionServiceDep,
    session: SessionDep,
    _: None = Depends(require_role("analyst")),
) -> ConnectionRead:
    """Create an encrypted connection profile."""
    if str(org_id) != context.org_id:
        raise AppError(403, "forbidden", "Organization mismatch.")
    connection = await service.create(org_id, uuid.UUID(context.user_id), payload)
    await record_audit(
        session,
        org_id=org_id,
        actor_id=uuid.UUID(context.user_id),
        action="connection.create",
        object_type="connection",
        object_id=connection.id,
        metadata={"engine": connection.engine, "host": connection.host},
    )
    await session.commit()
    return ConnectionRead.model_validate(connection)


@router.get("/connections/{connection_id}", response_model=ConnectionRead)
async def get_connection(connection_id: uuid.UUID, context: AuthDep, service: ConnectionServiceDep) -> ConnectionRead:
    """Fetch a connection (credentials never included)."""
    connection = await service.get(uuid.UUID(context.org_id), connection_id)
    return ConnectionRead.model_validate(connection)


@router.patch("/connections/{connection_id}", response_model=ConnectionRead)
async def update_connection(
    connection_id: uuid.UUID,
    payload: ConnectionUpdate,
    context: AuthDep,
    service: ConnectionServiceDep,
    session: SessionDep,
    _: None = Depends(require_role("analyst")),
) -> ConnectionRead:
    """Update a connection profile."""
    connection = await service.update(uuid.UUID(context.org_id), connection_id, payload)
    await record_audit(
        session,
        org_id=uuid.UUID(context.org_id),
        actor_id=uuid.UUID(context.user_id),
        action="connection.update",
        object_type="connection",
        object_id=connection.id,
    )
    await session.commit()
    return ConnectionRead.model_validate(connection)


@router.delete("/connections/{connection_id}", status_code=204)
async def delete_connection(
    connection_id: uuid.UUID,
    context: AuthDep,
    service: ConnectionServiceDep,
    session: SessionDep,
    _: None = Depends(require_role("admin")),
) -> Response:
    """Delete a connection."""
    await service.delete(uuid.UUID(context.org_id), connection_id)
    await record_audit(
        session,
        org_id=uuid.UUID(context.org_id),
        actor_id=uuid.UUID(context.user_id),
        action="connection.delete",
        object_type="connection",
        object_id=connection_id,
    )
    await session.commit()
    return Response(status_code=204)
