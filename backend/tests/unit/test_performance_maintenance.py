"""Tests for performance and maintenance analyzers."""

from __future__ import annotations

from app.analyzers.base import RuleSettings, ScanContext, get_analyzers
from app.connectors.base import (
    ExplainResult,
    QueryStat,
    SchemaSnapshotData,
    TableInfo,
    TableStats,
)
from app.services.analyzer_service import skipped_analyzers
from app.services.explain_parser import parse_explain_text


def test_explain_parser_extracts_all_nodes() -> None:
    plan = (
        "Nested Loop  (cost=0.00..100.00 rows=50000 width=8)\n"
        "  ->  Seq Scan on orders  (cost=0.00..10.00 rows=50000 width=8)\n"
        "  ->  Sort  (cost=0.00..5.00 rows=20000 width=8)"
    )
    parsed = parse_explain_text(plan)
    assert parsed.estimated_rows == 50_000
    assert set(parsed.node_types) == {"Nested Loop", "Seq Scan", "Sort"}


def _context() -> ScanContext:
    snapshot = SchemaSnapshotData(
        engine="postgres",
        database="demo",
        tables={"public.orders": TableInfo(schema="public", name="orders", estimated_rows=200_000)},
    )
    return ScanContext(
        engine="postgres",
        snapshot=snapshot,
        table_stats={
            "public.orders": TableStats(
                schema="public",
                table="orders",
                row_count=200_000,
                dead_tuples=60_000,
                size_bytes=50_000_000,
            )
        },
        query_stats=(
            QueryStat("abc123", "SELECT 1", calls=10, mean_ms=350.0, total_ms=3500.0),
            QueryStat("abc123", "SELECT 2", calls=10, mean_ms=360.0, total_ms=3600.0),
        ),
        explain_plans=(ExplainResult("plan", ("Nested Loop", "Seq Scan", "Sort"), 50_000),),
        settings={"PERF002": RuleSettings(config={"min_variants": 2})},
    )


def test_performance_rules_detect_all_problems() -> None:
    ids: set[str] = set()
    for analyzer in get_analyzers("postgres"):
        if not analyzer.rule_id.startswith("PERF"):
            continue
        ids.update(finding.rule_id for finding in analyzer.run(_context()))
    assert ids == {f"PERF{index:03d}" for index in range(1, 6)}


def test_query_stats_unavailable_reports_explicit_skips() -> None:
    context = _context()
    context.query_stats_available = False
    context.query_stats_reason = "performance_schema_disabled"
    analyzers = [analyzer for analyzer in get_analyzers("postgres") if analyzer.rule_id in {"PERF001", "PERF002"}]
    assert [(item.rule_id, item.reason) for item in skipped_analyzers(context, analyzers)] == [
        ("PERF001", "performance_schema_disabled"),
        ("PERF002", "performance_schema_disabled"),
    ]


def test_maintenance_rules_detect_all_problems() -> None:
    ids: set[str] = set()
    for analyzer in get_analyzers("postgres"):
        if not analyzer.rule_id.startswith("MNT"):
            continue
        ids.update(finding.rule_id for finding in analyzer.run(_context()))
    assert ids == {f"MNT{index:03d}" for index in range(1, 5)}


def test_postgres_only_maintenance_rules_are_excluded_for_mysql() -> None:
    ids = {analyzer.rule_id for analyzer in get_analyzers("mysql") if analyzer.rule_id.startswith("MNT")}
    assert ids == {"MNT001", "MNT004"}
