"""Scan orchestration: persistence, analyzer execution and progress updates."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import cast

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.analyzers.base import SEVERITY_ORDER, AnalyzerSkip, FindingDraft, Severity
from app.core.config import Settings
from app.core.crypto import KeyRing
from app.core.errors import AppError
from app.models.connection import Connection
from app.models.scan import Finding, Report, Scan, ScanAnalyzerStatus, ScoreCategory, Snapshot
from app.services.alert_service import AlertService
from app.services.analyzer_service import AnalyzerService
from app.services.connection_service import ConnectionService
from app.services.introspection_service import IntrospectionService
from app.services.scoring import compute_score


@dataclass(frozen=True)
class ScanTrend:
    """One point in the historical score series."""

    scan_id: uuid.UUID
    started_at: datetime
    finished_at: datetime | None
    score: float | None
    finding_count: int


class ScanService:
    """Create scans, run them in a worker session and expose results."""

    def __init__(self, session: AsyncSession, settings: Settings, keyring: KeyRing) -> None:
        self.session = session
        self.settings = settings
        self.keyring = keyring

    async def enqueue(self, org_id: uuid.UUID, connection_id: uuid.UUID, triggered_by: uuid.UUID | None) -> Scan:
        """Validate the target and persist a queued scan."""
        connection = await self.session.get(Connection, connection_id)
        if connection is None or connection.org_id != org_id or not connection.is_active:
            raise AppError(404, "connection_not_found", "Active connection not found.")
        scan = Scan(
            org_id=org_id,
            connection_id=connection_id,
            status="queued",
            stage="queued",
            progress=0,
            triggered_by=triggered_by,
        )
        self.session.add(scan)
        await self.session.flush()
        await self.session.commit()
        return scan

    async def execute(self, scan_id: uuid.UUID, session_factory: async_sessionmaker[AsyncSession]) -> None:
        """Capture a snapshot, run analyzers, persist findings and update the score."""
        async with session_factory() as session:
            scan = await session.get(Scan, scan_id)
            if scan is None:
                raise AppError(404, "scan_not_found", "Scan not found.")
            try:
                await self._advance(session, scan, "connecting", 10)
                connections = ConnectionService(session, self.keyring, self.settings)
                introspection = IntrospectionService(session, connections, self.settings)
                snapshot = await introspection.capture(scan.org_id, scan.connection_id)
                scan.snapshot_id = snapshot.id

                await self._advance(session, scan, "analyzing", 55)
                analysis = await AnalyzerService(session).analyze(snapshot.id, scan.org_id)

                await self._advance(session, scan, "scoring", 85)
                self._persist_findings(session, scan.id, list(analysis.findings))
                self._persist_analyzer_status(session, scan.id, list(analysis.skipped))
                result = compute_score(analysis.findings)
                for category in result.categories:
                    session.add(
                        ScoreCategory(
                            scan_id=scan.id,
                            category=category.category,
                            score=category.score,
                            penalty=category.penalty,
                        )
                    )
                scan.score = result.score
                scan.status = "done"
                await AlertService(session, self.settings).deliver_for_scan(scan)
                scan.stage = "done"
                scan.progress = 100
                scan.finished_at = datetime.now(UTC)
                scan.error = None
                await session.commit()
            except Exception as exc:
                scan.status = "failed"
                scan.stage = "failed"
                scan.error = {"message": str(exc)[:500], "type": type(exc).__name__}
                scan.finished_at = datetime.now(UTC)
                await session.commit()
                raise

    async def _advance(self, session: AsyncSession, scan: Scan, stage: str, progress: int) -> None:
        scan.status = "running"
        scan.stage = stage
        scan.progress = progress
        await session.commit()

    def _persist_findings(self, session: AsyncSession, scan_id: uuid.UUID, drafts: list[FindingDraft]) -> None:
        now = datetime.now(UTC)
        for draft in drafts:
            session.add(
                Finding(
                    scan_id=scan_id,
                    created_at=now,
                    rule_id=draft.rule_id,
                    category=draft.category,
                    severity=draft.severity,
                    object_ref=draft.object_ref,
                    title=draft.title,
                    description=draft.description,
                    evidence=draft.evidence,
                    recommendation=draft.recommendation,
                    suggested_sql=draft.suggested_sql,
                    status="open",
                )
            )

    def _persist_analyzer_status(self, session: AsyncSession, scan_id: uuid.UUID, skipped: list[AnalyzerSkip]) -> None:
        now = datetime.now(UTC)
        for item in skipped:
            session.add(
                ScanAnalyzerStatus(
                    scan_id=scan_id,
                    created_at=now,
                    rule_id=item.rule_id,
                    category=item.category,
                    analyzer=item.analyzer,
                    reason=item.reason,
                    status="not_analyzed",
                )
            )

    async def get(self, scan_id: uuid.UUID, org_id: uuid.UUID) -> Scan:
        """Load a scan owned by the organization."""
        scan = await self.session.get(Scan, scan_id)
        if scan is None or scan.org_id != org_id:
            raise AppError(404, "scan_not_found", "Scan not found.")
        return scan

    async def findings(self, scan_id: uuid.UUID, org_id: uuid.UUID) -> list[Finding]:
        """Return findings ordered by severity for one scan."""
        await self.get(scan_id, org_id)
        result = await self.session.scalars(select(Finding).where(Finding.scan_id == scan_id))
        findings = list(result.all())
        findings.sort(
            key=lambda item: (
                SEVERITY_ORDER[cast(Severity, item.severity)],
                item.rule_id,
                item.object_ref,
            )
        )
        return findings

    async def analyzer_status(self, scan_id: uuid.UUID, org_id: uuid.UUID) -> list[ScanAnalyzerStatus]:
        """Return analyzers that were not evaluated for one scan."""
        await self.get(scan_id, org_id)
        result = await self.session.scalars(
            select(ScanAnalyzerStatus)
            .where(ScanAnalyzerStatus.scan_id == scan_id)
            .order_by(ScanAnalyzerStatus.rule_id, ScanAnalyzerStatus.created_at)
        )
        return list(result.all())

    async def reports(self, scan_id: uuid.UUID, org_id: uuid.UUID) -> list[Report]:
        """Return report metadata for one scan."""
        await self.get(scan_id, org_id)
        result = await self.session.scalars(
            select(Report).where(Report.scan_id == scan_id).order_by(Report.created_at.desc())
        )
        return list(result.all())

    async def snapshots(self, connection_id: uuid.UUID, org_id: uuid.UUID) -> list[Snapshot]:
        """Return stored snapshots for one connection, newest first."""
        connection = await self.session.get(Connection, connection_id)
        if connection is None or connection.org_id != org_id:
            raise AppError(404, "connection_not_found", "Connection not found.")
        result = await self.session.scalars(
            select(Snapshot).where(Snapshot.connection_id == connection_id).order_by(Snapshot.captured_at.desc())
        )
        return list(result.all())

    async def trends(self, connection_id: uuid.UUID, org_id: uuid.UUID) -> list[ScanTrend]:
        """Return the score history for a connection."""
        connection = await self.session.get(Connection, connection_id)
        if connection is None or connection.org_id != org_id:
            raise AppError(404, "connection_not_found", "Connection not found.")
        result = await self.session.execute(
            select(
                Scan.id,
                Scan.started_at,
                Scan.finished_at,
                Scan.score,
                func.count(Finding.id),
            )
            .outerjoin(Finding, Finding.scan_id == Scan.id)
            .where(Scan.connection_id == connection_id, Scan.status == "done")
            .group_by(Scan.id, Scan.started_at, Scan.finished_at, Scan.score)
            .order_by(Scan.started_at)
        )
        return [
            ScanTrend(
                scan_id=row[0],
                started_at=row[1],
                finished_at=row[2],
                score=float(row[3]) if row[3] is not None else None,
                finding_count=int(row[4]),
            )
            for row in result.all()
        ]
