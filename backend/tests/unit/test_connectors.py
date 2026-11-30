"""Unit tests for connector data structures and secure helpers."""

from __future__ import annotations

import pytest

from app.connectors.base import (
    ColumnInfo,
    ConnectionSpec,
    ExplainResult,
    ForeignKeyInfo,
    IndexInfo,
    QueryStat,
    SampleStats,
    SchemaSnapshotData,
    TableInfo,
    TableStats,
)
from app.connectors.factory import build_spec, make_connector
from app.connectors.mysql import MySQLConnector
from app.connectors.postgres import PostgresConnector
from app.core.errors import AppError
from app.services.explain_parser import parse_explain_text
from app.services.sampling import mask_value, summarize_sample
from app.services.sql_guard import ensure_single_select, fingerprint


def test_snapshot_json_roundtrip() -> None:
    snapshot = SchemaSnapshotData(
        engine="postgres",
        database="demo",
        tables={
            "public.orders": TableInfo(
                schema="public",
                name="orders",
                columns=(ColumnInfo("id", "integer", False, True), ColumnInfo("total", "numeric", True)),
                indexes=(IndexInfo("ix_orders_id", "public.orders", ("id",), True, "btree"),),
                foreign_keys=(
                    ForeignKeyInfo("fk_customer", "public.orders", ("customer_id",), "public.customers", ("id",)),
                ),
                estimated_rows=1000,
            )
        },
        table_stats={"public.orders": TableStats(schema="public", table="orders", row_count=1000)},
        samples={
            "public.orders.total": SampleStats(
                table="public.orders", column="total", sampled_rows=100, distinct_count=80
            )
        },
        query_stats=(QueryStat(fingerprint="select-orders", sample_text="SELECT * FROM orders", calls=4),),
        query_stats_available=False,
        query_stats_reason="performance_schema_disabled",
        explain_plans=(ExplainResult(plan_text="Seq Scan on orders", node_types=("Seq Scan",), estimated_rows=1000),),
    )
    rebuilt = SchemaSnapshotData.from_json(snapshot.to_json())
    assert rebuilt.tables["public.orders"].columns[0].is_primary_key
    assert rebuilt.tables["public.orders"].indexes[0].columns == ("id",)
    assert rebuilt.tables["public.orders"].foreign_keys[0].ref_table == "public.customers"
    assert rebuilt.tables["public.orders"].estimated_rows == 1000
    assert rebuilt.table_stats["public.orders"].row_count == 1000
    assert rebuilt.samples["public.orders.total"].distinct_count == 80
    assert rebuilt.query_stats[0].fingerprint == "select-orders"
    assert rebuilt.query_stats_available is False
    assert rebuilt.query_stats_reason == "performance_schema_disabled"
    assert rebuilt.explain_plans[0].node_types == ("Seq Scan",)


def test_sampling_never_keeps_raw_values() -> None:
    rows = [
        {"value": "juan@example.com"},
        {"value": "juan@example.com"},
        {"value": None},
        {"value": 12345678901234},
    ]
    stats = summarize_sample(rows, schema="public", table="customers", column="email", limit=100)
    serialized = str(stats)
    assert "juan@example.com" not in serialized
    assert "12345678901234" not in serialized
    assert stats.null_count == 1
    assert stats.distinct_count == 2
    assert stats.pattern_counts.get("email") == 2
    assert mask_value("abc@example.com") == "a***@e***"


def test_sql_guard_single_select() -> None:
    assert ensure_single_select("SELECT 1;") == "SELECT 1"
    for bad in ("DELETE FROM t", "SELECT 1; SELECT 2", "SELECT * INTO other FROM t"):
        with pytest.raises(AppError):
            ensure_single_select(bad)


def test_fingerprint_normalizes_literals() -> None:
    first = fingerprint("SELECT * FROM orders WHERE total > 100 AND status = 'paid'", "postgres")
    second = fingerprint("SELECT * FROM orders WHERE total > 999 AND status = 'open'", "postgres")
    assert first == second
    assert "?" in first


def test_explain_parser() -> None:
    pg = parse_explain_text("Seq Scan on orders  (cost=0.00..10.00 rows=42 width=8)")
    assert "Seq Scan" in pg.node_types
    assert pg.estimated_rows == 42
    mysql = parse_explain_text("{'table': 'orders', 'type': 'ALL', 'rows': 100}")
    assert "ALL" in mysql.node_types


def test_connector_factory() -> None:
    spec = build_spec(
        engine="postgres",
        host="localhost",
        port=5432,
        database="demo",
        username="demo_ro",
        password="secret",
        statement_timeout_ms=1000,
        row_limit=50,
    )
    assert isinstance(make_connector(spec), PostgresConnector)
    mysql_spec = build_spec(
        engine="mysql",
        host="localhost",
        port=3306,
        database="demo",
        username="demo_ro",
        password="secret",
    )
    assert isinstance(make_connector(mysql_spec), MySQLConnector)
    assert mysql_spec.row_limit == 100
    with pytest.raises(AppError):
        build_spec(
            engine="sqlite",
            host="localhost",
            port=1,
            database="d",
            username="u",
            password="p",
        )


def test_connection_spec_is_dataclass() -> None:
    spec = ConnectionSpec("postgres", "h", 5432, "d", "u", "p")
    assert spec.ssl_mode == "require"
