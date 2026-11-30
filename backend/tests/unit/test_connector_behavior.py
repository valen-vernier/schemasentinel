"""Behavior tests for both connectors using in-memory fake query results."""

from __future__ import annotations

from typing import Any

import pymysql
import pytest

from app.connectors import postgres as postgres_module
from app.connectors.base import ConnectionSpec, QueryStatsResult, SchemaSnapshotData
from app.connectors.mysql import MySQLConnector
from app.connectors.postgres import PostgresConnector
from app.core.errors import AppError

_SPEC = ConnectionSpec(
    engine="postgres",
    host="localhost",
    port=5432,
    database="demo",
    username="demo_ro",
    password="pw",
    statement_timeout_ms=1000,
    row_limit=50,
)


class _Cursor:
    """Minimal async cursor that mirrors psycopg's fetch API."""

    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self.rows = rows

    async def fetchone(self) -> dict[str, Any] | None:
        return self.rows[0] if self.rows else None

    async def fetchall(self) -> list[dict[str, Any]]:
        return list(self.rows)


class _SetupConnection:
    """Minimal async connection that records session setup statements."""

    def __init__(self) -> None:
        self.statements: list[str] = []
        self.commits = 0

    async def execute(self, query: object, params: object = None) -> _Cursor:
        self.statements.append(str(query))
        return _Cursor([])

    async def commit(self) -> None:
        self.commits += 1


class _Connection:
    """Minimal async connection that routes statements to canned rows."""

    def __init__(self, *, superuser: bool = False) -> None:
        self.superuser = superuser

    async def __aenter__(self) -> _Connection:
        return self

    async def __aexit__(self, *_args: object) -> None:
        return None

    async def execute(self, query: object, params: object = None) -> _Cursor:
        text = str(query)
        if "current_user AS role, version()" in text:
            return _Cursor([{"role": "demo_ro", "version": "PostgreSQL 16.0, compiled by gcc"}])
        if "rolsuper" in text:
            return _Cursor(
                [
                    {
                        "role": "demo_ro",
                        "rolsuper": self.superuser,
                        "rolcreatedb": False,
                        "rolcreaterole": False,
                        "read_only": "on",
                    }
                ]
            )
        if "format_type" in text:
            return _Cursor(
                [
                    {
                        "schema_name": "public",
                        "table_name": "customers",
                        "column_name": "id",
                        "data_type": "integer",
                        "not_null": True,
                        "column_default": None,
                        "is_pk": True,
                        "estimated_rows": 100,
                    },
                    {
                        "schema_name": "public",
                        "table_name": "customers",
                        "column_name": "email",
                        "data_type": "text",
                        "not_null": False,
                        "column_default": None,
                        "is_pk": False,
                        "estimated_rows": 100,
                    },
                ]
            )
        if "pg_indexes" in text:
            return _Cursor(
                [
                    {
                        "schemaname": "public",
                        "tablename": "customers",
                        "indexname": "customers_pkey",
                        "indexdef": "CREATE UNIQUE INDEX customers_pkey ON public.customers USING btree (id)",
                    }
                ]
            )
        if "pg_get_constraintdef" in text:
            return _Cursor(
                [
                    {
                        "schema_name": "public",
                        "table_name": "customers",
                        "name": "fk_orders",
                        "definition": "FOREIGN KEY (id) REFERENCES public.orders(id)",
                    }
                ]
            )
        if "n_live_tup" in text:
            return _Cursor(
                [
                    {
                        "n_live_tup": 100,
                        "n_dead_tup": 4,
                        "seq_scan": 9,
                        "seq_tup_read": 900,
                        "idx_scan": 1,
                        "size_bytes": 4096,
                        "last_vacuum": "2026-11-01",
                        "last_analyze": "2026-11-02",
                    }
                ]
            )
        if "EXPLAIN" in text:
            return _Cursor([{"QUERY PLAN": "Seq Scan on customers  (cost=0.00..10.00 rows=5 width=8)"}])
        if "current_setting('shared_preload_libraries')" in text:
            return _Cursor([{"setting": "pg_stat_statements"}])
        if "pg_stat_statements" in text:
            return _Cursor(
                [
                    {
                        "fingerprint": "1",
                        "query": "SELECT * FROM customers WHERE id = 42",
                        "calls": 3,
                        "total_ms": 30.0,
                        "mean_ms": 10.0,
                        "rows": 3,
                    }
                ]
            )
        if "AS value" in text:
            return _Cursor([{"value": "one@example.com"}, {"value": "two@example.com"}, {"value": None}])
        return _Cursor([])


@pytest.mark.asyncio
async def test_postgres_connect_commits_read_only_session(monkeypatch: pytest.MonkeyPatch) -> None:
    connection = _SetupConnection()

    async def fake_connect(**_kwargs: object) -> _SetupConnection:
        return connection

    monkeypatch.setattr(postgres_module.psycopg.AsyncConnection, "connect", fake_connect)

    connected = await PostgresConnector(_SPEC)._connect()

    assert connected is connection
    assert any("TRANSACTION READ ONLY" in statement for statement in connection.statements)
    assert connection.commits == 1


@pytest.mark.asyncio
async def test_postgres_connector_with_fake_connection(monkeypatch: pytest.MonkeyPatch) -> None:
    async def connect(self: PostgresConnector) -> _Connection:
        return _Connection()

    monkeypatch.setattr(PostgresConnector, "_connect", connect)
    connector = PostgresConnector(_SPEC)

    tested = await connector.test_connection()
    assert tested.ok and tested.read_only
    await connector.verify_read_only()
    snapshot = await connector.introspect_schema()
    table = snapshot.tables["public.customers"]
    assert table.columns[0].is_primary_key
    assert table.indexes[0].unique
    assert table.foreign_keys[0].ref_table == "public.orders"
    stats = await connector.get_table_stats("public", "customers")
    assert stats.row_count == 100 and stats.seq_scan_ratio == 0.9
    sample = await connector.sample_column("public", "customers", "email", 10)
    assert sample.pattern_counts.get("email") == 2
    explained = await connector.explain("SELECT * FROM customers")
    assert explained.estimated_rows == 5
    queries = await connector.get_query_stats()
    assert queries.available
    assert queries.stats[0].calls == 3


@pytest.mark.asyncio
async def test_postgres_rejects_superuser(monkeypatch: pytest.MonkeyPatch) -> None:
    async def connect(self: PostgresConnector) -> _Connection:
        return _Connection(superuser=True)

    monkeypatch.setattr(PostgresConnector, "_connect", connect)
    with pytest.raises(AppError) as exc:
        await PostgresConnector(_SPEC).verify_read_only()
    assert exc.value.code == "role_not_read_only"


class _MySQLConnector(MySQLConnector):
    """MySQL connector with query execution replaced by canned rows."""

    def __init__(self, spec: ConnectionSpec, *, writable: bool = False) -> None:
        super().__init__(spec)
        self.writable = writable

    async def _query(self, statement: str, params: tuple[object, ...] = ()) -> list[dict[str, Any]]:
        text = statement.upper()
        if "VERSION()" in text:
            return [{"version": "8.0.36", "role": "demo_ro@localhost"}]
        if "SHOW GRANTS" in text:
            grant = "GRANT ALL PRIVILEGES ON *.* TO `demo_ro`" if self.writable else "GRANT SELECT ON *.* TO `demo_ro`"
            return [{"Grants for demo_ro": grant}]
        if "TRANSACTION_READ_ONLY" in text:
            return [{"transaction_read_only": 1}]
        if "INFORMATION_SCHEMA.COLUMNS" in text:
            return [
                {
                    "schema_name": "demo",
                    "table_name": "customers",
                    "column_name": "id",
                    "data_type": "int",
                    "nullable": "NO",
                    "column_default": None,
                    "column_key": "PRI",
                },
                {
                    "schema_name": "demo",
                    "table_name": "customers",
                    "column_name": "email",
                    "data_type": "varchar(255)",
                    "nullable": "YES",
                    "column_default": None,
                    "column_key": "",
                },
            ]
        if "INFORMATION_SCHEMA.STATISTICS" in text:
            return [
                {
                    "table_name": "customers",
                    "index_name": "PRIMARY",
                    "column_name": "id",
                    "non_unique": 0,
                    "seq": 1,
                    "method": "BTREE",
                }
            ]
        if "KEY_COLUMN_USAGE" in text:
            return [
                {
                    "table_name": "customers",
                    "name": "fk_orders",
                    "column_name": "id",
                    "ref_table": "orders",
                    "ref_column": "id",
                    "position": 1,
                }
            ]
        if "INFORMATION_SCHEMA.TABLES" in text:
            return [
                {
                    "table_name": "customers",
                    "row_count": 100,
                    "size_bytes": 4096,
                    "created": "2026-11-01",
                    "updated": "2026-11-02",
                    "Check_time": "2026-11-03",
                }
            ]
        if "SHOW TABLE STATUS" in text:
            return [{"Check_time": "2026-11-03"}]
        if "AS VALUE" in text:
            return [{"value": "one@example.com"}, {"value": None}]
        if "EXPLAIN" in text:
            return [{"table": "customers", "type": "ALL", "rows": 100}]
        if "@@PERFORMANCE_SCHEMA" in text:
            return [{"enabled": 1}]
        if "SETUP_CONSUMERS" in text:
            return [{"ENABLED": "YES"}]
        if "PERFORMANCE_SCHEMA" in text:
            return [
                {
                    "query": "SELECT * FROM customers WHERE id = 42",
                    "calls": 4,
                    "total_wait": 40_000_000_000,
                    "mean_wait": 10_000_000_000,
                    "rows_examined": 400,
                },
                {
                    "query": "SELECT ENABLED FROM performance_schema.setup_consumers WHERE NAME = 'statements_digest'",
                    "calls": 20,
                    "total_wait": 900_000_000_000,
                    "mean_wait": 45_000_000_000,
                    "rows_examined": 200,
                },
                {
                    "query": "SELECT @@performance_schema AS enabled",
                    "calls": 20,
                    "total_wait": 800_000_000_000,
                    "mean_wait": 40_000_000_000,
                    "rows_examined": 20,
                },
            ]
        return []


@pytest.mark.asyncio
async def test_mysql_connector_with_fake_queries() -> None:
    spec = ConnectionSpec(
        engine="mysql",
        host="localhost",
        port=3306,
        database="demo",
        username="demo_ro",
        password="pw",
        statement_timeout_ms=1000,
        row_limit=50,
    )
    connector = _MySQLConnector(spec)
    tested = await connector.test_connection()
    assert tested.ok and tested.read_only
    await connector.verify_read_only()
    snapshot: SchemaSnapshotData = await connector.introspect_schema()
    table = snapshot.tables["demo.customers"]
    assert table.columns[0].is_primary_key
    assert table.indexes[0].unique
    assert table.foreign_keys[0].columns == ("id",)
    assert table.estimated_rows == 100
    stats = await connector.get_table_stats("demo", "customers")
    assert stats.row_count == 100 and stats.size_bytes == 4096
    sample = await connector.sample_column("demo", "customers", "email", 10)
    assert sample.pattern_counts.get("email") == 1
    explained = await connector.explain("SELECT * FROM customers")
    assert "ALL" in explained.node_types
    queries = await connector.get_query_stats()
    assert queries.available
    assert len(queries.stats) == 1
    assert queries.stats[0].total_ms == 40.0
    assert queries.stats[0].mean_ms == 10.0
    assert "performance_schema" not in queries.stats[0].sample_text.lower()


@pytest.mark.asyncio
async def test_mysql_query_stats_reports_access_denied() -> None:
    class _DeniedConnector(_MySQLConnector):
        async def _query(self, statement: str, params: tuple[object, ...] = ()) -> list[dict[str, Any]]:
            if "PERFORMANCE_SCHEMA" in statement.upper():
                raise pymysql.MySQLError(1142, "access denied")
            return await super()._query(statement, params)

    connector = _DeniedConnector(ConnectionSpec("mysql", "localhost", 3306, "demo", "demo_ro", "pw"))
    queries = await connector.get_query_stats()
    assert queries == QueryStatsResult(available=False, reason="performance_schema_access_denied")


@pytest.mark.asyncio
async def test_mysql_rejects_write_grants() -> None:
    spec = ConnectionSpec("mysql", "localhost", 3306, "demo", "demo_ro", "pw")
    with pytest.raises(AppError) as exc:
        await _MySQLConnector(spec, writable=True).verify_read_only()
    assert exc.value.code == "role_not_read_only"
