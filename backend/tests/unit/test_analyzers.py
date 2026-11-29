"""Unit tests for the analyzer registry and built-in design/index rules."""

from __future__ import annotations

from app.analyzers.base import RuleSettings, ScanContext, get_analyzers
from app.connectors.base import (
    ColumnInfo,
    ForeignKeyInfo,
    IndexInfo,
    SampleStats,
    SchemaSnapshotData,
    TableInfo,
    TableStats,
)


def _snapshot() -> SchemaSnapshotData:
    customers = TableInfo(
        schema="public",
        name="customers",
        columns=(
            ColumnInfo("id", "integer", False, True),
            ColumnInfo("email", "text", True),
            ColumnInfo("phone1", "varchar(50)", True),
            ColumnInfo("phone2", "varchar(50)", True),
            ColumnInfo("phoneNumber", "varchar(50)", True),
            ColumnInfo("price", "double precision", True),
            ColumnInfo("created", "varchar(30)", True),
            ColumnInfo("tags", "text", True),
        ),
        estimated_rows=50_000,
    )
    orders = TableInfo(
        schema="public",
        name="orders",
        columns=(
            ColumnInfo("id", "integer", False),
            ColumnInfo("customer_id", "integer", True),
            ColumnInfo("status", "varchar(20)", True),
        ),
        indexes=(
            IndexInfo("ix_orders_id", "public.orders", ("id",)),
            IndexInfo("ix_orders_id_status", "public.orders", ("id", "status")),
            IndexInfo("ix_orders_status", "public.orders", ("status",)),
        ),
        foreign_keys=(
            ForeignKeyInfo("fk_orders_customer", "public.orders", ("customer_id",), "public.customers", ("id",)),
        ),
        estimated_rows=50_000,
    )
    wide = TableInfo(
        schema="public",
        name="wide_events",
        columns=tuple(ColumnInfo(f"attr_{index}", "text", True) for index in range(20)),
    )
    return SchemaSnapshotData(
        engine="postgres",
        database="demo",
        tables={
            "public.customers": customers,
            "public.orders": orders,
            "public.wide_events": wide,
        },
    )


def _context() -> ScanContext:
    return ScanContext(
        engine="postgres",
        snapshot=_snapshot(),
        table_stats={
            "public.orders": TableStats(
                schema="public",
                table="orders",
                row_count=50_000,
                seq_scan=100,
                idx_scan=1,
            )
        },
        samples={
            ("public.customers", "email"): SampleStats(
                table="public.customers",
                column="email",
                sampled_rows=60,
                null_count=0,
                pattern_counts={"delimited": 12, "email": 40},
            ),
            ("public.customers", "created"): SampleStats(
                table="public.customers",
                column="created",
                sampled_rows=60,
                pattern_counts={"date": 55},
            ),
        },
        index_usage={("public.orders", "ix_orders_status"): 0},
    )


def test_registry_filters_engines_and_disabled_rules() -> None:
    all_ids = {analyzer.rule_id for analyzer in get_analyzers("postgres")}
    assert len(all_ids) == 36
    assert all_ids == (
        {f"IDX{index:03d}" for index in range(1, 6)}
        | {f"DSN{index:03d}" for index in range(1, 10)}
        | {f"PII{index:03d}" for index in range(1, 7)}
        | {"DQ001", "DQ002", "DQ003", "DQ004", "DQ005", "DQ009", "DQ010"}
        | {f"PERF{index:03d}" for index in range(1, 6)}
        | {f"MNT{index:03d}" for index in range(1, 5)}
    )
    mysql_ids = {analyzer.rule_id for analyzer in get_analyzers("mysql")}
    assert mysql_ids == all_ids - {"MNT002", "MNT003"}
    enabled = get_analyzers("postgres", {"IDX001": RuleSettings(enabled=False)})
    assert "IDX001" not in {analyzer.rule_id for analyzer in enabled}


def test_index_rules_detect_all_index_problems() -> None:
    context = _context()
    ids: set[str] = set()
    for analyzer in get_analyzers("postgres"):
        if not analyzer.rule_id.startswith("IDX"):
            continue
        for finding in analyzer.run(context):
            ids.add(finding.rule_id)
            assert finding.suggested_sql is None or finding.suggested_sql.startswith("--")
    assert ids == {f"IDX{index:03d}" for index in range(1, 6)}


def test_design_rules_detect_all_design_problems() -> None:
    context = _context()
    ids: set[str] = set()
    for analyzer in get_analyzers("postgres"):
        if not analyzer.rule_id.startswith("DSN"):
            continue
        ids.update(finding.rule_id for finding in analyzer.run(context))
    assert ids == {f"DSN{index:03d}" for index in range(1, 10)}


def test_severity_override_is_applied() -> None:
    context = _context()
    context.settings["IDX005"] = RuleSettings(severity_override="critical")
    analyzer = next(item for item in get_analyzers("postgres") if item.rule_id == "IDX005")
    findings = analyzer.run(context)
    assert findings
    assert all(finding.severity == "critical" for finding in findings)
