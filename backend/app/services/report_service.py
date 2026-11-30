"""Generate HTML, PDF and XLSX report artifacts for completed scans."""

from __future__ import annotations

import json
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from html import escape
from pathlib import Path
from typing import Literal

from openpyxl import Workbook
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.connectors.base import SchemaSnapshotData
from app.core.config import Settings
from app.core.errors import AppError
from app.models.scan import Finding, Report, Scan, ScanAnalyzerStatus, Snapshot

ReportFormat = Literal["html", "pdf", "xlsx"]

REPORT_MEDIA_TYPES: dict[ReportFormat, str] = {
    "html": "text/html; charset=utf-8",
    "pdf": "application/pdf",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


@dataclass(frozen=True)
class ReportRow:
    """One finding as displayed in a report artifact."""

    rule_id: str
    severity: str
    object_ref: str
    title: str
    recommendation: str
    evidence: dict[str, object]


@dataclass(frozen=True)
class StatusRow:
    """One analyzer status as displayed in a report artifact."""

    rule_id: str
    status: str
    reason: str


def finding_row(item: Finding) -> ReportRow:
    """Convert a persisted finding into a report row."""
    return ReportRow(
        rule_id=item.rule_id,
        severity=item.severity,
        object_ref=item.object_ref,
        title=item.title,
        recommendation=item.recommendation,
        evidence=item.evidence,
    )


def status_row(item: ScanAnalyzerStatus) -> StatusRow:
    """Convert a persisted analyzer status into a report row."""
    return StatusRow(rule_id=item.rule_id, status=item.status, reason=item.reason)


def render_report_html(
    engine: str,
    database: str,
    score: float | None,
    rows: Sequence[ReportRow],
    statuses: Sequence[StatusRow] = (),
) -> str:
    """Render a Spanish HTML report."""
    body = "".join(
        "<tr>"
        f"<td>{escape(item.rule_id)}</td>"
        f"<td>{escape(item.severity)}</td>"
        f"<td>{escape(item.object_ref)}</td>"
        f"<td>{escape(item.title)}</td>"
        f"<td>{escape(item.recommendation)}</td>"
        "</tr>"
        for item in rows
    )
    status_items = "".join(
        f"<li>{escape(item.rule_id)} — No analizado: {escape(item.reason)}</li>" for item in statuses
    )
    status_section = f"<h2>Análisis omitidos</h2><ul>{status_items}</ul>" if statuses else ""
    score_text = f"{score:.2f}" if score is not None else "-"
    return (
        "<!doctype html><html lang='es'><head><meta charset='utf-8'>"
        "<title>Informe SchemaSentinel</title>"
        "<style>body{font-family:sans-serif;margin:2rem;color:#172033}"
        "table{border-collapse:collapse;width:100%}th,td{border:1px solid #ccd;padding:.4rem;text-align:left}"
        "th{background:#eef2f7}</style></head><body>"
        f"<h1>Informe SchemaSentinel — {escape(database)}</h1>"
        f"<p>Motor: {escape(engine)} · Puntaje: {score_text} · Hallazgos: {len(rows)}</p>"
        "<table><thead><tr><th>Regla</th><th>Severidad</th><th>Objeto</th>"
        "<th>Hallazgo</th><th>Recomendación</th></tr></thead>"
        f"<tbody>{body}</tbody></table>{status_section}</body></html>"
    )


def write_report_xlsx(path: Path, rows: Sequence[ReportRow], statuses: Sequence[StatusRow] = ()) -> None:
    """Write findings and analyzer statuses to an XLSX workbook."""
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Hallazgos"
    sheet.append(["Regla", "Severidad", "Objeto", "Título", "Recomendación", "Evidencia"])
    for item in rows:
        sheet.append(
            [
                item.rule_id,
                item.severity,
                item.object_ref,
                item.title,
                item.recommendation,
                json.dumps(item.evidence, ensure_ascii=False, default=str),
            ]
        )
    status_sheet = workbook.create_sheet("No analizados")
    status_sheet.append(["Regla", "Estado", "Motivo"])
    for status_item in statuses:
        status_sheet.append([status_item.rule_id, status_item.status, status_item.reason])
    workbook.save(path)


def write_report_pdf(path: Path, rows: Sequence[ReportRow], statuses: Sequence[StatusRow] = ()) -> None:
    """Write a PDF, preferring WeasyPrint with a dependency-free fallback."""
    try:
        from weasyprint import HTML

        HTML(string=_render_pdf_html(rows, statuses)).write_pdf(str(path))
    except OSError:
        _write_simple_pdf(path, rows, statuses)


def _render_pdf_html(rows: Sequence[ReportRow], statuses: Sequence[StatusRow]) -> str:
    items = "".join(
        f"<li>{escape(item.rule_id)} — {escape(item.severity)} — {escape(item.object_ref)}: {escape(item.title)}</li>"
        for item in rows
    )
    status_items = "".join(
        f"<li>No analizado: {escape(item.rule_id)} — {escape(item.reason)}</li>" for item in statuses
    )
    return (
        "<!doctype html><html lang='es'><meta charset='utf-8'>"
        f"<body><h1>Informe SchemaSentinel</h1><ul>{items}</ul><ul>{status_items}</ul></body></html>"
    )


def _pdf_text(value: str) -> str:
    return (
        value.encode("cp1252", "replace")
        .decode("latin-1")
        .replace("\\", "\\\\")
        .replace("(", "\\(")
        .replace(")", "\\)")
    )


def _write_simple_pdf(path: Path, rows: Sequence[ReportRow], statuses: Sequence[StatusRow]) -> None:
    lines = ["SchemaSentinel - Informe", f"Hallazgos: {len(rows)}"]
    lines.extend(f"{item.rule_id} | {item.severity} | {item.object_ref} | {item.title}" for item in rows[:40])
    lines.extend(f"No analizado: {item.rule_id} | {item.reason}" for item in statuses[:20])
    stream = "BT /F1 10 Tf 50 790 Td 14 TL\n"
    stream += "\n".join(f"({_pdf_text(line)}) Tj T*" for line in lines)
    stream += "\nET"
    content = stream.encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        f"<< /Length {len(content)} >>\nstream\n".encode("ascii") + content + b"\nendstream",
    ]
    output = b"%PDF-1.4\n"
    offsets: list[int] = []
    for number, obj in enumerate(objects, 1):
        offsets.append(len(output))
        output += f"{number} 0 obj\n".encode("ascii") + obj + b"\nendobj\n"
    xref_position = len(output)
    output += f"xref\n0 {len(objects) + 1}\n".encode("ascii") + b"0000000000 65535 f \n"
    output += b"".join(f"{offset:010d} 00000 n \n".encode("ascii") for offset in offsets)
    output += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_position}\n%%EOF\n".encode(
        "ascii"
    )
    path.write_bytes(output)


class ReportService:
    """Create immutable-on-disk report artifacts and their metadata rows."""

    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.session = session
        self.settings = settings

    async def generate(
        self,
        scan_id: uuid.UUID,
        org_id: uuid.UUID,
        report_format: ReportFormat,
        created_by: uuid.UUID | None,
    ) -> Report:
        """Render a report and persist a reference to the generated file."""
        scan = await self.session.get(Scan, scan_id)
        if scan is None or scan.org_id != org_id:
            raise AppError(404, "scan_not_found", "Scan not found.")
        if scan.status != "done" or scan.snapshot_id is None:
            raise AppError(409, "scan_not_finished", "Only completed scans can be reported.")
        snapshot = await self._snapshot_data(scan.snapshot_id, org_id)
        result = await self.session.scalars(select(Finding).where(Finding.scan_id == scan_id))
        rows = [finding_row(item) for item in result.all()]
        status_result = await self.session.scalars(
            select(ScanAnalyzerStatus).where(ScanAnalyzerStatus.scan_id == scan_id)
        )
        statuses = [status_row(item) for item in status_result.all()]
        score = float(scan.score) if scan.score is not None else None
        html = render_report_html(snapshot.engine, snapshot.database, score, rows, statuses)

        directory = Path(self.settings.reports_dir)
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{scan_id}.{report_format}"
        if report_format == "html":
            path.write_text(html, encoding="utf-8")
        elif report_format == "xlsx":
            write_report_xlsx(path, rows, statuses)
        else:
            write_report_pdf(path, rows, statuses)

        report = Report(
            scan_id=scan_id,
            format=report_format,
            storage_path=str(path),
            created_by=created_by,
        )
        self.session.add(report)
        await self.session.commit()
        return report

    async def _snapshot_data(self, snapshot_id: uuid.UUID, org_id: uuid.UUID) -> SchemaSnapshotData:
        snapshot = await self.session.get(Snapshot, snapshot_id)
        if snapshot is None or snapshot.org_id != org_id:
            raise AppError(404, "snapshot_not_found", "Snapshot not found.")
        return SchemaSnapshotData.from_json(snapshot.schema_json)

    async def get(self, report_id: uuid.UUID, org_id: uuid.UUID) -> Report:
        """Load a report owned by the organization."""
        report = await self.session.get(Report, report_id)
        scan = await self.session.get(Scan, report.scan_id) if report is not None else None
        if report is None or scan is None or scan.org_id != org_id:
            raise AppError(404, "report_not_found", "Report not found.")
        return report
