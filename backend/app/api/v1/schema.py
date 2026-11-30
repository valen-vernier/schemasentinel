"""Connection testing, snapshots and data dictionary endpoints."""

from __future__ import annotations

import uuid
from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps import (
    AuthDep,
    ConnectionServiceDep,
    SessionDep,
    SettingsDep,
    require_role,
)
from app.schemas.schema import ConnectionTestRead, DictionaryEntryRead, FindingDraftRead, SnapshotRead
from app.services.analyzer_service import AnalyzerService
from app.services.introspection_service import IntrospectionService

router = APIRouter(tags=["schema"])


def introspection_service(
    session: SessionDep, connections: ConnectionServiceDep, settings: SettingsDep
) -> IntrospectionService:
    """Provide an introspection service."""
    return IntrospectionService(session, connections, settings)


IntrospectionDep = Annotated[IntrospectionService, Depends(introspection_service)]


def analyzer_service(session: SessionDep) -> AnalyzerService:
    """Provide an analyzer service."""
    return AnalyzerService(session)


AnalyzerServiceDep = Annotated[AnalyzerService, Depends(analyzer_service)]


@router.post("/connections/{connection_id}/test", response_model=ConnectionTestRead)
async def test_connection(
    connection_id: uuid.UUID, context: AuthDep, service: IntrospectionDep, session: SessionDep
) -> ConnectionTestRead:
    """Test a connection and verify that its role cannot write."""
    result = await service.test(uuid.UUID(context.org_id), connection_id)
    await session.commit()
    return ConnectionTestRead(**asdict(result))


@router.post("/connections/{connection_id}/snapshot", response_model=SnapshotRead, status_code=201)
async def capture_snapshot(
    connection_id: uuid.UUID,
    context: AuthDep,
    service: IntrospectionDep,
    session: SessionDep,
    _: None = Depends(require_role("analyst")),
) -> SnapshotRead:
    """Capture a schema snapshot and populate the data dictionary."""
    snapshot = await service.capture(uuid.UUID(context.org_id), connection_id)
    await session.commit()
    return SnapshotRead.model_validate(snapshot)


@router.get("/snapshots/{snapshot_id}/dictionary", response_model=list[DictionaryEntryRead])
async def get_dictionary(
    snapshot_id: uuid.UUID, context: AuthDep, service: IntrospectionDep
) -> list[DictionaryEntryRead]:
    """Return the data dictionary of a snapshot."""
    entries = await service.dictionary(snapshot_id, uuid.UUID(context.org_id))
    return [DictionaryEntryRead.model_validate(entry) for entry in entries]


@router.post("/snapshots/{snapshot_id}/analyze", response_model=list[FindingDraftRead])
async def analyze_snapshot(
    snapshot_id: uuid.UUID,
    context: AuthDep,
    service: AnalyzerServiceDep,
    _: None = Depends(require_role("analyst")),
) -> list[FindingDraftRead]:
    """Run enabled analyzers and return advisory finding drafts."""
    result = await service.analyze(snapshot_id, uuid.UUID(context.org_id))
    return [FindingDraftRead(**draft.to_dict()) for draft in result.findings]
