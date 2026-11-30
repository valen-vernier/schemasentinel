"""Scan orchestration, results, trends, diff, reports and progress endpoints."""

from __future__ import annotations

import asyncio
import uuid
from pathlib import Path
from typing import Annotated, cast

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    AuthDep,
    ConnectionServiceDep,
    SessionDep,
    SettingsDep,
    TaskQueueDep,
    require_role,
)
from app.core.config import Settings, get_settings
from app.core.crypto import get_keyring
from app.core.database import get_session
from app.core.errors import AppError
from app.core.security import decode_token
from app.models.identity import Membership
from app.models.scan import Scan
from app.schemas.scan import (
    AnalyzerStatusRead,
    FindingRead,
    ReportCreate,
    ReportFormat,
    ReportRead,
    ScanProgressRead,
    ScanRead,
    ScanTrendRead,
    SchemaChangeRead,
)
from app.schemas.schema import SnapshotRead
from app.services.introspection_service import IntrospectionService
from app.services.report_service import REPORT_MEDIA_TYPES, ReportService
from app.services.scan_service import ScanService
from app.services.schema_diff import diff_snapshots

router = APIRouter(tags=["scans"])


def scan_service(session: SessionDep, settings: SettingsDep) -> ScanService:
    """Provide a scan service with the configured key ring."""
    return ScanService(session, settings, get_keyring(settings))


ScanServiceDep = Annotated[ScanService, Depends(scan_service)]


def report_service(session: SessionDep, settings: SettingsDep) -> ReportService:
    """Provide a report rendering service."""
    return ReportService(session, settings)


ReportServiceDep = Annotated[ReportService, Depends(report_service)]


def introspection_service(
    session: SessionDep, connections: ConnectionServiceDep, settings: SettingsDep
) -> IntrospectionService:
    """Provide an introspection service for snapshot diffing."""
    return IntrospectionService(session, connections, settings)


IntrospectionDep = Annotated[IntrospectionService, Depends(introspection_service)]


@router.post("/connections/{connection_id}/scans", response_model=ScanRead, status_code=202)
async def enqueue_scan(
    connection_id: uuid.UUID,
    context: AuthDep,
    service: ScanServiceDep,
    queue: TaskQueueDep,
    _: None = Depends(require_role("analyst")),
) -> ScanRead:
    """Queue a full audit for one connection."""
    scan = await service.enqueue(uuid.UUID(context.org_id), connection_id, uuid.UUID(context.user_id))
    await queue.enqueue_job("run_scan", str(scan.id))
    return ScanRead.model_validate(scan)


@router.get("/scans/{scan_id}", response_model=ScanRead)
async def get_scan(scan_id: uuid.UUID, context: AuthDep, service: ScanServiceDep) -> ScanRead:
    """Return the current state of one scan."""
    scan = await service.get(scan_id, uuid.UUID(context.org_id))
    return ScanRead.model_validate(scan)


@router.get("/scans/{scan_id}/findings", response_model=list[FindingRead])
async def get_findings(scan_id: uuid.UUID, context: AuthDep, service: ScanServiceDep) -> list[FindingRead]:
    """Return persisted findings for one scan."""
    findings = await service.findings(scan_id, uuid.UUID(context.org_id))
    return [FindingRead.model_validate(item) for item in findings]


@router.get("/scans/{scan_id}/analyzer-status", response_model=list[AnalyzerStatusRead])
async def get_analyzer_status(
    scan_id: uuid.UUID, context: AuthDep, service: ScanServiceDep
) -> list[AnalyzerStatusRead]:
    """Return analyzers that were not evaluated for one scan."""
    statuses = await service.analyzer_status(scan_id, uuid.UUID(context.org_id))
    return [AnalyzerStatusRead.model_validate(item) for item in statuses]


@router.get("/connections/{connection_id}/snapshots", response_model=list[SnapshotRead])
async def list_snapshots(connection_id: uuid.UUID, context: AuthDep, service: ScanServiceDep) -> list[SnapshotRead]:
    """List snapshots available for comparison."""
    snapshots = await service.snapshots(connection_id, uuid.UUID(context.org_id))
    return [SnapshotRead.model_validate(item) for item in snapshots]


@router.get("/connections/{connection_id}/trends", response_model=list[ScanTrendRead])
async def get_trends(connection_id: uuid.UUID, context: AuthDep, service: ScanServiceDep) -> list[ScanTrendRead]:
    """Return the historical score series for a connection."""
    trends = await service.trends(connection_id, uuid.UUID(context.org_id))
    return [ScanTrendRead.model_validate(item) for item in trends]


@router.get("/snapshots/{snapshot_id}/diff", response_model=list[SchemaChangeRead])
async def diff_snapshot(
    snapshot_id: uuid.UUID,
    against_snapshot_id: uuid.UUID,
    context: AuthDep,
    service: IntrospectionDep,
) -> list[SchemaChangeRead]:
    """Compare one snapshot with an older snapshot from the same organization."""
    org_id = uuid.UUID(context.org_id)
    before = await service.snapshot_data(against_snapshot_id, org_id)
    after = await service.snapshot_data(snapshot_id, org_id)
    return [SchemaChangeRead(**vars(change)) for change in diff_snapshots(before, after)]


@router.get("/scans/{scan_id}/reports", response_model=list[ReportRead])
async def list_reports(scan_id: uuid.UUID, context: AuthDep, service: ScanServiceDep) -> list[ReportRead]:
    """List report artifacts generated for one scan."""
    reports = await service.reports(scan_id, uuid.UUID(context.org_id))
    return [ReportRead.model_validate(item) for item in reports]


@router.post("/scans/{scan_id}/reports", response_model=ReportRead, status_code=201)
async def generate_report(
    scan_id: uuid.UUID,
    payload: ReportCreate,
    context: AuthDep,
    service: ReportServiceDep,
    _: None = Depends(require_role("analyst")),
) -> ReportRead:
    """Generate a Spanish report artifact for a completed scan."""
    report = await service.generate(
        scan_id,
        uuid.UUID(context.org_id),
        payload.format,
        uuid.UUID(context.user_id),
    )
    return ReportRead.model_validate(report)


@router.get("/reports/{report_id}/download")
async def download_report(
    report_id: uuid.UUID,
    context: AuthDep,
    service: ReportServiceDep,
    settings: SettingsDep,
) -> FileResponse:
    """Download a generated report after verifying organization ownership."""
    report = await service.get(report_id, uuid.UUID(context.org_id))
    base = Path(settings.reports_dir).resolve()
    path = Path(report.storage_path).resolve()
    if not path.is_relative_to(base) or not path.is_file():
        raise AppError(404, "report_file_missing", "Report file is missing.")
    media_type = REPORT_MEDIA_TYPES[cast(ReportFormat, report.format)]
    return FileResponse(path, media_type=media_type, filename=f"schemasentinel-{report_id}.{report.format}")


@router.websocket("/ws/scans/{scan_id}/progress")
async def scan_progress(
    websocket: WebSocket,
    scan_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> None:
    """Stream scan progress over WebSocket using the JWT in the ``token`` query parameter."""
    token = websocket.query_params.get("token")
    if not token:
        await websocket.close(code=4401)
        return
    try:
        claims = decode_token(token, settings, "access")
    except AppError:
        await websocket.close(code=4401)
        return
    result = await session.execute(select(Membership).where(Membership.user_id == uuid.UUID(str(claims["sub"]))))
    membership = result.scalars().first()
    if membership is None:
        await websocket.close(code=4403)
        return
    await websocket.accept()
    last: tuple[str, str, int, float | None, str] | None = None
    try:
        for _ in range(120):
            scan = await session.get(Scan, scan_id)
            if scan is None or scan.org_id != membership.org_id:
                await websocket.close(code=4404)
                return
            message = str((scan.error or {}).get("message", scan.stage))
            payload = ScanProgressRead(
                scan_id=scan.id,
                status=scan.status,
                stage=scan.stage,
                progress=scan.progress,
                score=float(scan.score) if scan.score is not None else None,
                message=message,
            )
            key = (scan.status, scan.stage, scan.progress, payload.score, message)
            if key != last:
                await websocket.send_json(payload.model_dump(mode="json"))
                last = key
            if scan.status in {"done", "failed", "cancelled"}:
                break
            await asyncio.sleep(0.5)
    except WebSocketDisconnect:
        return
    await websocket.close()
