"""Read-only MySQL connector."""

from __future__ import annotations

import asyncio
from typing import Any

import pymysql
from pymysql.cursors import DictCursor

from app.connectors.base import (
    ColumnInfo,
    ConnectionTest,
    DatabaseConnector,
    ExplainResult,
    ForeignKeyInfo,
    IndexInfo,
    QueryStat,
    QueryStatsResult,
    SampleConfig,
    SampleStats,
    SchemaSnapshotData,
    TableInfo,
    TableStats,
)
from app.core.errors import AppError
from app.core.logging import get_logger

logger = get_logger(__name__)

_WRITE_PRIVILEGES = ("INSERT", "UPDATE", "DELETE", "CREATE", "DROP", "ALTER", "ALL PRIVILEGES")
_INTERNAL_QUERY_MARKERS = ("performance_schema", "information_schema", "select @@")
_PICOSECONDS_PER_MS = 1_000_000_000


class MySQLConnector(DatabaseConnector):
    """Introspect and sample a target MySQL database with read-only sessions."""

    def _connect(self) -> pymysql.connections.Connection:
        options: dict[str, Any] = {
            "host": self.spec.host,
            "port": self.spec.port,
            "user": self.spec.username,
            "password": self.spec.password,
            "database": self.spec.database,
            "charset": "utf8mb4",
            "connect_timeout": 5,
            "cursorclass": DictCursor,
            "autocommit": False,
        }
        if self.spec.ssl_mode != "disable":
            options["ssl"] = {"ssl": {}}
        connection = pymysql.connect(**options)
        with connection.cursor() as cursor:
            cursor.execute("SET SESSION TRANSACTION READ ONLY")
            cursor.execute(f"SET SESSION MAX_EXECUTION_TIME = {self.spec.statement_timeout_ms}")
        return connection

    async def _query(self, statement: str, params: tuple[object, ...] = ()) -> list[dict[str, Any]]:
        def execute() -> list[dict[str, Any]]:
            connection = self._connect()
            try:
                with connection.cursor() as cursor:
                    cursor.execute(statement, params)
                    return [dict(row) for row in cursor.fetchall()]
            finally:
                connection.close()

        return await asyncio.to_thread(execute)

    async def test_connection(self) -> ConnectionTest:
        """Verify connectivity and report server/role information."""
        try:
            rows = await self._query("SELECT VERSION() AS version, CURRENT_USER() AS role")
        except pymysql.MySQLError as exc:
            return ConnectionTest(ok=False, message=f"Connection failed: {type(exc).__name__}")
        row = rows[0]
        return ConnectionTest(
            ok=True,
            message="Connection successful.",
            role=str(row["role"]),
            server_version=str(row["version"]),
            read_only=await self._read_only(),
        )

    async def _read_only(self) -> bool:
        grants = await self._query("SHOW GRANTS FOR CURRENT_USER()")
        text = " ".join(str(next(iter(row.values()))).upper() for row in grants)
        has_write = any(privilege in text for privilege in _WRITE_PRIVILEGES)
        rows = await self._query("SELECT @@SESSION.transaction_read_only AS transaction_read_only")
        transaction_read_only = bool(rows[0]["transaction_read_only"]) if rows else False
        return not has_write and transaction_read_only

    async def verify_read_only(self) -> None:
        """Reject write-capable MySQL users with an actionable message."""
        if not await self._read_only():
            raise AppError(
                403,
                "role_not_read_only",
                "The MySQL user has write privileges. Create a SELECT-only role "
                "(see docs/SECURITY.md) and use it for scans.",
            )

    async def introspect_schema(self) -> SchemaSnapshotData:
        """Read columns, indexes and foreign keys from information_schema."""
        columns = await self._query(
            """
            SELECT TABLE_SCHEMA AS schema_name, TABLE_NAME AS table_name,
                   COLUMN_NAME AS column_name, COLUMN_TYPE AS data_type,
                   IS_NULLABLE AS nullable, COLUMN_DEFAULT AS column_default,
                   COLUMN_KEY AS column_key
            FROM information_schema.COLUMNS
            WHERE TABLE_SCHEMA = %s ORDER BY TABLE_NAME, ORDINAL_POSITION
            """,
            (self.spec.database,),
        )
        indexes = await self._query(
            """
            SELECT TABLE_NAME AS table_name, INDEX_NAME AS index_name, COLUMN_NAME AS column_name,
                   NON_UNIQUE AS non_unique, SEQ_IN_INDEX AS seq, INDEX_TYPE AS method
            FROM information_schema.STATISTICS
            WHERE TABLE_SCHEMA = %s ORDER BY TABLE_NAME, INDEX_NAME, SEQ_IN_INDEX
            """,
            (self.spec.database,),
        )
        foreign_keys = await self._query(
            """
            SELECT k.TABLE_NAME AS table_name, k.CONSTRAINT_NAME AS name,
                   k.COLUMN_NAME AS column_name, k.REFERENCED_TABLE_NAME AS ref_table,
                   k.REFERENCED_COLUMN_NAME AS ref_column, k.ORDINAL_POSITION AS position
            FROM information_schema.KEY_COLUMN_USAGE k
            WHERE k.TABLE_SCHEMA = %s AND k.REFERENCED_TABLE_NAME IS NOT NULL
            ORDER BY k.TABLE_NAME, k.CONSTRAINT_NAME, k.ORDINAL_POSITION
            """,
            (self.spec.database,),
        )
        row_counts = await self._query(
            """
            SELECT TABLE_NAME AS table_name, TABLE_ROWS AS row_count
            FROM information_schema.TABLES WHERE TABLE_SCHEMA = %s
            """,
            (self.spec.database,),
        )

        snapshot = SchemaSnapshotData(engine="mysql", database=self.spec.database)
        tables: dict[str, TableInfo] = {}
        for row in columns:
            key = f"{row['schema_name']}.{row['table_name']}"
            column = ColumnInfo(
                name=str(row["column_name"]),
                data_type=str(row["data_type"]),
                nullable=str(row["nullable"]).upper() == "YES",
                is_primary_key=str(row["column_key"]).upper() == "PRI",
                default=str(row["column_default"]) if row["column_default"] is not None else None,
            )
            current = tables.get(key)
            if current is None:
                current = TableInfo(schema=str(row["schema_name"]), name=str(row["table_name"]))
                tables[key] = current
            tables[key] = TableInfo(
                schema=current.schema,
                name=current.name,
                columns=(*current.columns, column),
                indexes=current.indexes,
                foreign_keys=current.foreign_keys,
                estimated_rows=current.estimated_rows,
            )

        index_groups: dict[tuple[str, str], tuple[list[str], bool, str]] = {}
        for row in indexes:
            group_key = (str(row["table_name"]), str(row["index_name"]))
            names, unique, method = index_groups.setdefault(
                group_key, ([], not bool(row["non_unique"]), str(row["method"] or "BTREE").lower())
            )
            names.append(str(row["column_name"]))
        for (table_name, name), (names, unique, method) in index_groups.items():
            key = f"{self.spec.database}.{table_name}"
            if key not in tables:
                continue
            table = tables[key]
            tables[key] = TableInfo(
                schema=table.schema,
                name=table.name,
                columns=table.columns,
                indexes=(
                    *table.indexes,
                    IndexInfo(name=name, table=key, columns=tuple(names), unique=unique, method=method),
                ),
                foreign_keys=table.foreign_keys,
                estimated_rows=table.estimated_rows,
            )

        fk_groups: dict[tuple[str, str], tuple[str, list[str], list[str]]] = {}
        for row in foreign_keys:
            group_key = (str(row["table_name"]), str(row["name"]))
            ref_table, columns_for_fk, ref_columns = fk_groups.setdefault(group_key, (str(row["ref_table"]), [], []))
            columns_for_fk.append(str(row["column_name"]))
            ref_columns.append(str(row["ref_column"]))
        for (table_name, name), (ref_table, fk_columns, ref_columns) in fk_groups.items():
            key = f"{self.spec.database}.{table_name}"
            if key not in tables:
                continue
            table = tables[key]
            tables[key] = TableInfo(
                schema=table.schema,
                name=table.name,
                columns=table.columns,
                indexes=table.indexes,
                foreign_keys=(
                    *table.foreign_keys,
                    ForeignKeyInfo(
                        name=name,
                        table=key,
                        columns=tuple(fk_columns),
                        ref_table=f"{self.spec.database}.{ref_table}",
                        ref_columns=tuple(ref_columns),
                    ),
                ),
                estimated_rows=table.estimated_rows,
            )

        for row in row_counts:
            key = f"{self.spec.database}.{row['table_name']}"
            if key in tables:
                table = tables[key]
                tables[key] = TableInfo(
                    schema=table.schema,
                    name=table.name,
                    columns=table.columns,
                    indexes=table.indexes,
                    foreign_keys=table.foreign_keys,
                    estimated_rows=int(row["row_count"] or 0),
                )
        snapshot.tables = tables
        return snapshot

    async def get_table_stats(self, schema: str, table: str) -> TableStats:
        """Read row estimates and size for one MySQL table."""
        from app.services.identifier import quote_identifier

        rows = await self._query(
            """
            SELECT TABLE_ROWS AS row_count, DATA_LENGTH + INDEX_LENGTH AS size_bytes,
                   CREATE_TIME AS created, UPDATE_TIME AS updated
            FROM information_schema.TABLES
            WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s
            """,
            (schema, table),
        )
        status = await self._query(f"SHOW TABLE STATUS FROM {quote_identifier(schema)} LIKE %s", (table,))
        row = rows[0] if rows else {}
        status_row = status[0] if status else {}
        return TableStats(
            schema=schema,
            table=table,
            row_count=int(row.get("row_count") or 0),
            size_bytes=int(row.get("size_bytes") or 0),
            last_analyze=str(status_row.get("Check_time")) if status_row.get("Check_time") else None,
        )

    async def sample_column(
        self, schema: str, table: str, column: str, limit: int, config: SampleConfig | None = None
    ) -> SampleStats:
        """Sample at most ``limit`` values, returning masked aggregates only."""
        from app.services.identifier import quote_identifier
        from app.services.sampling import summarize_sample

        capped = max(1, min(limit, self.spec.row_limit))
        identifier = f"{quote_identifier(schema)}.{quote_identifier(table)}"
        rows = await self._query(f"SELECT {quote_identifier(column)} AS value FROM {identifier} LIMIT {capped}")
        return summarize_sample(rows, schema=schema, table=table, column=column, limit=capped, config=config)

    async def get_orphan_count(self, child_table: str, child_column: str, parent_table: str, parent_column: str) -> int:
        """Count child rows without a matching parent using a read-only anti-join."""
        from app.services.identifier import quote_identifier

        child_schema, _, child_name = child_table.partition(".")
        if not child_name:
            child_schema, child_name = self.spec.database, child_schema
        parent_schema, _, parent_name = parent_table.partition(".")
        if not parent_name:
            parent_schema, parent_name = child_schema, parent_schema
        child = f"{quote_identifier(child_schema)}.{quote_identifier(child_name)}"
        parent = f"{quote_identifier(parent_schema)}.{quote_identifier(parent_name)}"
        rows = await self._query(
            f"SELECT COUNT(*) AS orphan_count FROM {child} AS c "
            f"LEFT JOIN {parent} AS p ON c.{quote_identifier(child_column)} = p.{quote_identifier(parent_column)} "
            f"WHERE c.{quote_identifier(child_column)} IS NOT NULL "
            f"AND p.{quote_identifier(parent_column)} IS NULL"
        )
        return int(rows[0].get("orphan_count", 0) if rows else 0)

    async def explain(self, query: str) -> ExplainResult:
        """Run EXPLAIN (without ANALYZE) on a validated SELECT."""
        from app.services.explain_parser import parse_explain_text
        from app.services.sql_guard import ensure_single_select

        safe_query = ensure_single_select(query)
        rows = await self._query("EXPLAIN " + safe_query)
        plan = "\n".join(str(row) for row in rows)
        return parse_explain_text(plan)

    async def get_query_stats(self) -> QueryStatsResult:
        """Read normalized digests from performance_schema when available."""
        from app.services.sql_guard import fingerprint

        try:
            preflight = await self._query("SELECT @@performance_schema AS enabled")
            if not preflight or int(preflight[0].get("enabled") or 0) != 1:
                return QueryStatsResult(available=False, reason="performance_schema_disabled")
            consumers = await self._query(
                "SELECT ENABLED FROM performance_schema.setup_consumers WHERE NAME = 'statements_digest'"
            )
            if not consumers or str(consumers[0].get("ENABLED", "")).upper() not in {"YES", "ON", "1"}:
                return QueryStatsResult(available=False, reason="statements_digest_consumer_disabled")
            rows = await self._query(
                """
                SELECT DIGEST_TEXT AS query, COUNT_STAR AS calls, SUM_TIMER_WAIT AS total_wait,
                       AVG_TIMER_WAIT AS mean_wait, SUM_ROWS_EXAMINED AS rows_examined
                FROM performance_schema.events_statements_summary_by_digest
                WHERE SCHEMA_NAME = %s AND DIGEST_TEXT LIKE 'SELECT %%'
                  AND DIGEST_TEXT NOT LIKE 'SELECT @@%%'
                  AND LOWER(DIGEST_TEXT) NOT LIKE '%%performance_schema%%'
                  AND LOWER(DIGEST_TEXT) NOT LIKE '%%information_schema%%'
                ORDER BY SUM_TIMER_WAIT DESC LIMIT 100
                """,
                (self.spec.database,),
            )
        except pymysql.MySQLError as exc:
            logger.info("performance_schema_digests_unavailable")
            denied = exc.args[0] in {1044, 1142}
            reason = "performance_schema_access_denied" if denied else "performance_schema_unavailable"
            return QueryStatsResult(available=False, reason=reason)
        target_rows = [
            row for row in rows if not any(marker in str(row["query"]).lower() for marker in _INTERNAL_QUERY_MARKERS)
        ]
        stats = tuple(
            QueryStat(
                fingerprint=fingerprint(str(row["query"]), "mysql"),
                sample_text=str(row["query"])[:500],
                calls=int(row["calls"] or 0),
                total_ms=float(row["total_wait"] or 0) / _PICOSECONDS_PER_MS,
                mean_ms=float(row["mean_wait"] or 0) / _PICOSECONDS_PER_MS,
                rows=int(row["rows_examined"] or 0),
            )
            for row in target_rows
        )
        return QueryStatsResult(stats=stats)
