"""Tests for schema snapshot diffing."""

from __future__ import annotations

from app.connectors.base import ColumnInfo, IndexInfo, SchemaSnapshotData, TableInfo
from app.services.schema_diff import diff_snapshots


def test_diff_reports_added_removed_and_changed_objects() -> None:
    before = SchemaSnapshotData(
        engine="postgres",
        database="demo",
        tables={
            "public.orders": TableInfo(
                schema="public",
                name="orders",
                columns=(ColumnInfo("id", "integer", False, True), ColumnInfo("old", "text", True)),
                indexes=(IndexInfo("ix_old", "public.orders", ("old",)),),
            ),
            "public.gone": TableInfo(schema="public", name="gone"),
        },
    )
    after = SchemaSnapshotData(
        engine="postgres",
        database="demo",
        tables={
            "public.orders": TableInfo(
                schema="public",
                name="orders",
                columns=(ColumnInfo("id", "bigint", False, True), ColumnInfo("new", "text", True)),
                indexes=(IndexInfo("ix_old", "public.orders", ("new",)),),
            ),
            "public.added": TableInfo(schema="public", name="added"),
        },
    )
    changes = {(item.change_type, item.object_type, item.object_ref) for item in diff_snapshots(before, after)}
    assert changes == {
        ("added", "table", "public.added"),
        ("removed", "table", "public.gone"),
        ("changed", "column", "public.orders.id"),
        ("removed", "column", "public.orders.old"),
        ("added", "column", "public.orders.new"),
        ("changed", "index", "public.orders.ix_old"),
    }


def test_identical_snapshots_have_no_diff() -> None:
    snapshot = SchemaSnapshotData(engine="mysql", database="demo")
    assert diff_snapshots(snapshot, snapshot) == []
