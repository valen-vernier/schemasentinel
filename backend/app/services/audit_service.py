"""Audit trail writes shared by service layer code."""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.governance import AuditLog


async def record_audit(
    session: AsyncSession,
    *,
    org_id: uuid.UUID,
    actor_id: uuid.UUID | None,
    action: str,
    object_type: str,
    object_id: uuid.UUID | None = None,
    metadata: dict[str, object] | None = None,
) -> None:
    """Append an audit event; the caller owns the transaction."""
    session.add(
        AuditLog(
            org_id=org_id,
            actor_id=actor_id,
            action=action,
            object_type=object_type,
            object_id=str(object_id) if object_id else None,
            metadata=metadata or {},
        )
    )
