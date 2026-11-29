"""Scheduling and alerting endpoints."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Response

from app.api.deps import AuthDep, SessionDep, SettingsDep, require_role
from app.core.errors import AppError
from app.schemas.governance import (
    AlertCreate,
    AlertRead,
    AlertUpdate,
    ScheduleCreate,
    ScheduleRead,
    ScheduleUpdate,
)
from app.services.alert_service import AlertService
from app.services.scheduler_service import SchedulerService

router = APIRouter(tags=["governance"])


def scheduler_service(session: SessionDep) -> SchedulerService:
    """Provide a scheduler service."""
    return SchedulerService(session)


SchedulerServiceDep = Annotated[SchedulerService, Depends(scheduler_service)]


def alert_service(session: SessionDep, settings: SettingsDep) -> AlertService:
    """Provide an alert service."""
    return AlertService(session, settings)


AlertServiceDep = Annotated[AlertService, Depends(alert_service)]


@router.get("/organizations/{org_id}/schedules", response_model=list[ScheduleRead])
async def list_schedules(org_id: uuid.UUID, context: AuthDep, service: SchedulerServiceDep) -> list[ScheduleRead]:
    """List recurring scan schedules."""
    if str(org_id) != context.org_id:
        raise AppError(403, "forbidden", "Organization mismatch.")
    rows = await service.list(org_id)
    return [ScheduleRead.model_validate(row) for row in rows]


@router.post("/organizations/{org_id}/schedules", response_model=ScheduleRead, status_code=201)
async def create_schedule(
    org_id: uuid.UUID,
    payload: ScheduleCreate,
    context: AuthDep,
    service: SchedulerServiceDep,
    _: None = Depends(require_role("analyst")),
) -> ScheduleRead:
    """Create a recurring scan schedule."""
    if str(org_id) != context.org_id:
        raise AppError(403, "forbidden", "Organization mismatch.")
    row = await service.create(org_id, uuid.UUID(context.user_id), payload)
    return ScheduleRead.model_validate(row)


@router.patch("/schedules/{schedule_id}", response_model=ScheduleRead)
async def update_schedule(
    schedule_id: uuid.UUID,
    payload: ScheduleUpdate,
    context: AuthDep,
    service: SchedulerServiceDep,
    _: None = Depends(require_role("analyst")),
) -> ScheduleRead:
    """Update a schedule."""
    row = await service.update(schedule_id, uuid.UUID(context.org_id), payload)
    return ScheduleRead.model_validate(row)


@router.delete("/schedules/{schedule_id}", status_code=204)
async def delete_schedule(
    schedule_id: uuid.UUID,
    context: AuthDep,
    service: SchedulerServiceDep,
    _: None = Depends(require_role("admin")),
) -> Response:
    """Delete a schedule."""
    await service.delete(schedule_id, uuid.UUID(context.org_id))
    return Response(status_code=204)


@router.get("/organizations/{org_id}/alerts", response_model=list[AlertRead])
async def list_alerts(org_id: uuid.UUID, context: AuthDep, service: AlertServiceDep) -> list[AlertRead]:
    """List alert channels."""
    if str(org_id) != context.org_id:
        raise AppError(403, "forbidden", "Organization mismatch.")
    rows = await service.list(org_id)
    return [AlertRead.model_validate(row) for row in rows]


@router.post("/organizations/{org_id}/alerts", response_model=AlertRead, status_code=201)
async def create_alert(
    org_id: uuid.UUID,
    payload: AlertCreate,
    context: AuthDep,
    service: AlertServiceDep,
    _: None = Depends(require_role("analyst")),
) -> AlertRead:
    """Create an alert channel."""
    if str(org_id) != context.org_id:
        raise AppError(403, "forbidden", "Organization mismatch.")
    row = await service.create(org_id, payload)
    return AlertRead.model_validate(row)


@router.patch("/alerts/{alert_id}", response_model=AlertRead)
async def update_alert(
    alert_id: uuid.UUID,
    payload: AlertUpdate,
    context: AuthDep,
    service: AlertServiceDep,
    _: None = Depends(require_role("analyst")),
) -> AlertRead:
    """Update an alert channel."""
    row = await service.update(alert_id, uuid.UUID(context.org_id), payload)
    return AlertRead.model_validate(row)


@router.delete("/alerts/{alert_id}", status_code=204)
async def delete_alert(
    alert_id: uuid.UUID,
    context: AuthDep,
    service: AlertServiceDep,
    _: None = Depends(require_role("admin")),
) -> Response:
    """Delete an alert channel."""
    await service.delete(alert_id, uuid.UUID(context.org_id))
    return Response(status_code=204)
