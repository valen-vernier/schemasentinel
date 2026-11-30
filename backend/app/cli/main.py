"""Standalone CLI for read-only schema audits."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import cast
from urllib.parse import unquote, urlparse

import typer

from app.analyzers.base import SEVERITY_ORDER, Engine, ScanContext, get_analyzers
from app.connectors.base import TableStats
from app.connectors.factory import build_spec, make_connector
from app.core.config import get_settings
from app.core.net import validate_target_host
from app.services.report_service import (
    ReportFormat,
    ReportRow,
    render_report_html,
    write_report_pdf,
    write_report_xlsx,
)
from app.services.scoring import compute_score

app = typer.Typer(add_completion=False, help="SchemaSentinel database auditing CLI.")

DEFAULT_PORTS = {"postgres": 5432, "postgresql": 5432, "mysql": 3306}


def _parse_dsn(dsn: str, engine: str | None) -> tuple[str, str, int, str, str, str]:
    parsed = urlparse(dsn)
    scheme = parsed.scheme.lower()
    selected = (engine or scheme).lower()
    if selected == "postgresql":
        selected = "postgres"
    if selected not in {"postgres", "mysql"}:
        raise typer.BadParameter("Engine must be postgres or mysql.")
    if parsed.hostname is None or not parsed.username or parsed.password is None:
        raise typer.BadParameter("DSN must include host, username and password.")
    database = parsed.path.lstrip("/")
    if not database:
        raise typer.BadParameter("DSN must include a database name.")
    port = parsed.port or DEFAULT_PORTS[scheme if scheme in DEFAULT_PORTS else selected]
    return selected, parsed.hostname, port, database, parsed.username, unquote(parsed.password)


async def _audit(
    dsn: str,
    engine: str | None,
    report_format: ReportFormat,
    output: Path,
) -> None:
    selected, host, port, database, username, password = _parse_dsn(dsn, engine)
    settings = get_settings()
    await validate_target_host(host, settings)
    spec = build_spec(
        engine=selected,
        host=host,
        port=port,
        database=database,
        username=username,
        password=password,
        ssl_mode="require",
        statement_timeout_ms=settings.statement_timeout_ms,
        row_limit=settings.sample_row_limit,
    )
    connector = make_connector(spec)
    await connector.verify_read_only()
    snapshot = await connector.introspect_schema()
    query_stats = await connector.get_query_stats()
    context = ScanContext(
        engine=cast(Engine, selected),
        snapshot=snapshot,
        table_stats={
            table.qualified_name: TableStats(
                schema=table.schema,
                table=table.name,
                row_count=table.estimated_rows,
            )
            for table in snapshot.tables.values()
        },
        query_stats=query_stats.stats,
        query_stats_available=query_stats.available,
        query_stats_reason=query_stats.reason,
    )
    drafts = []
    for analyzer in get_analyzers(context.engine, context.settings):
        drafts.extend(analyzer.run(context))
    drafts.sort(key=lambda item: (SEVERITY_ORDER[item.severity], item.rule_id, item.object_ref))
    score = compute_score(drafts).score
    rows = tuple(
        ReportRow(
            rule_id=item.rule_id,
            severity=item.severity,
            object_ref=item.object_ref,
            title=item.title,
            recommendation=item.recommendation,
            evidence=item.evidence,
        )
        for item in drafts
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    if report_format == "html":
        output.write_text(render_report_html(selected, database, score, rows), encoding="utf-8")
    elif report_format == "xlsx":
        write_report_xlsx(output, rows)
    else:
        write_report_pdf(output, rows)
    typer.echo(f"Informe {report_format} generado: {output} · puntaje {score:.2f} · hallazgos {len(rows)}")


@app.command()
def scan(
    dsn: str = typer.Option(..., "--dsn", help="postgresql://user:password@host:5432/database"),
    engine: str | None = typer.Option(None, "--engine", help="Override the DSN scheme."),
    report_format: str = typer.Option("html", "--format", help="html, pdf or xlsx"),
    out: Path | None = typer.Option(None, "--out", help="Output file path."),
) -> None:
    """Run analyzers against one database and write a report."""
    if report_format not in {"html", "pdf", "xlsx"}:
        raise typer.BadParameter("--format must be html, pdf or xlsx.")
    output = out or Path(f"schemasentinel-report.{report_format}")
    asyncio.run(_audit(dsn, engine, cast(ReportFormat, report_format), output))
