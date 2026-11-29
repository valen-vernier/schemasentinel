"""Alert channel management and score-drop delivery."""

from __future__ import annotations

import asyncio
import builtins
import smtplib
import uuid
from datetime import UTC, datetime
from email.message import EmailMessage

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError
from app.models.connection import Connection
from app.models.governance import Alert, AlertEvent, Schedule
from app.models.scan import Scan
from app.schemas.governance import AlertCreate, AlertUpdate


class AlertService:
    """Manage alert channels and notify on score regressions."""

    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.session = session
        self.settings = settings

    async def list(self, org_id: uuid.UUID) -> builtins.list[Alert]:
        """List alert channels for an organization."""
        result = await self.session.scalars(select(Alert).where(Alert.org_id == org_id).order_by(Alert.id))
        return list(result.all())

    async def create(self, org_id: uuid.UUID, payload: AlertCreate) -> Alert:
        """Create an alert channel after validating an optional schedule."""
        if payload.schedule_id is not None:
            await self._schedule(payload.schedule_id, org_id)
        alert = Alert(
            org_id=org_id,
            schedule_id=payload.schedule_id,
            channel=payload.channel,
            target=payload.target,
            enabled=True,
        )
        self.session.add(alert)
        await self.session.commit()
        return alert

    async def update(self, alert_id: uuid.UUID, org_id: uuid.UUID, payload: AlertUpdate) -> Alert:
        """Apply a partial alert update."""
        alert = await self.get(alert_id, org_id)
        if payload.target is not None:
            alert.target = payload.target
        if payload.enabled is not None:
            alert.enabled = payload.enabled
        await self.session.commit()
        return alert

    async def delete(self, alert_id: uuid.UUID, org_id: uuid.UUID) -> None:
        """Delete an alert channel."""
        alert = await self.get(alert_id, org_id)
        await self.session.delete(alert)
        await self.session.commit()

    async def get(self, alert_id: uuid.UUID, org_id: uuid.UUID) -> Alert:
        """Load an alert owned by the organization."""
        alert = await self.session.get(Alert, alert_id)
        if alert is None or alert.org_id != org_id:
            raise AppError(404, "alert_not_found", "Alert not found.")
        return alert

    async def _schedule(self, schedule_id: uuid.UUID, org_id: uuid.UUID) -> Schedule:
        result = await self.session.scalars(
            select(Schedule)
            .join(Connection, Connection.id == Schedule.connection_id)
            .where(Schedule.id == schedule_id, Connection.org_id == org_id)
        )
        schedule = result.first()
        if schedule is None:
            raise AppError(404, "schedule_not_found", "Schedule not found.")
        return schedule

    async def deliver_for_scan(self, scan: Scan) -> builtins.list[AlertEvent]:
        """Send alerts when a completed scan drops the score past a threshold."""
        if scan.score is None or scan.status != "done":
            return []
        previous = await self.session.scalar(
            select(Scan.score)
            .where(
                Scan.connection_id == scan.connection_id,
                Scan.status == "done",
                Scan.started_at < scan.started_at,
            )
            .order_by(Scan.started_at.desc())
            .limit(1)
        )
        if previous is None:
            return []
        drop = float(previous) - float(scan.score)
        alerts = list(
            (
                await self.session.scalars(select(Alert).where(Alert.org_id == scan.org_id, Alert.enabled.is_(True)))
            ).all()
        )
        events: list[AlertEvent] = []
        for alert in alerts:
            threshold = 10
            if alert.schedule_id is not None:
                schedule = await self.session.get(Schedule, alert.schedule_id)
                if schedule is not None:
                    threshold = schedule.alert_threshold
            if drop < threshold:
                continue
            payload = {
                "scan_id": str(scan.id),
                "connection_id": str(scan.connection_id),
                "previous_score": float(previous),
                "score": float(scan.score),
                "drop": drop,
            }
            status, detail = await self._deliver(alert.channel, alert.target, payload)
            event = AlertEvent(
                scan_id=scan.id,
                channel=alert.channel,
                status=status,
                payload={"detail": detail, **payload},
                created_at=datetime.now(UTC),
            )
            self.session.add(event)
            events.append(event)
        if events:
            await self.session.commit()
        return events

    async def _deliver(self, channel: str, target: str, payload: dict[str, object]) -> tuple[str, str]:
        if channel == "webhook":
            try:
                async with httpx.AsyncClient(timeout=5.0) as client:
                    response = await client.post(target, json=payload)
                return ("sent" if response.is_success else "failed", str(response.status_code))
            except httpx.HTTPError:
                return "failed", "webhook request failed"
        try:
            await asyncio.to_thread(self._send_email_sync, target, payload)
            return "sent", "accepted"
        except (OSError, smtplib.SMTPException):
            return "failed", "smtp delivery failed"

    def _send_email_sync(self, target: str, payload: dict[str, object]) -> None:
        message = EmailMessage()
        message["Subject"] = "SchemaSentinel: caída del puntaje"
        message["From"] = self.settings.alert_smtp_user or "sentinel@localhost"
        message["To"] = target
        message.set_content(
            f"El puntaje cayó de {payload['previous_score']} a {payload['score']} en la auditoría {payload['scan_id']}."
        )
        with smtplib.SMTP(self.settings.alert_smtp_host, self.settings.alert_smtp_port, timeout=5) as client:
            if self.settings.alert_smtp_user and self.settings.alert_smtp_password:
                client.starttls()
                client.login(self.settings.alert_smtp_user, self.settings.alert_smtp_password)
            client.send_message(message)
