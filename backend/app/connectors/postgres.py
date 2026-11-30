"""Read-only PostgreSQL connector."""

from __future__ import annotations

import re
from typing import Any

import psycopg
from psycopg import sql

from app.connectors.base import (
    ConnectionTest,
    DatabaseConnector,
    ExplainResult,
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


def _split_qualified(value: str, default_schema: str) -> tuple[str, str]:
    schema, separator, table = value.partition(".")
    return (schema, table) if separator else (default_schema, schema)


_INDEX_COLUMNS = re.compile(r"\(([^)]*)\)")
_FK_PARTS = re.compile(r"FOREIGN KEY \(([^)]*)\) REFERENCES\s+([^\s(]+)\s*\(([^)]*)\)", re.IGNORECASE)


class PostgresConnector(DatabaseConnector):
    """Introspect and sample a target PostgreSQL database with read-only sessions."""

    async def _connect(self) -> psycopg.AsyncConnection[dict[str, Any]]:
        sslmode = self.spec.ssl_mode
        if sslmode not in {"disable", "allow", "prefer", "require", "verify-ca", "verify-full"}:
            sslmode = "require"
        connection = await psycopg.AsyncConnection.connect(
            host=self.spec.host,
            port=self.spec.port,
            dbname=self.spec.database,
            user=self.spec.username,
            password=self.spec.password,
            sslmode=sslmode,
            connect_timeout=5,
            row_factory=psycopg.rows.dict_row,
        )
        await connection.execute("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY")
        await connection.execute(f"SET statement_timeout = {self.spec.statement_timeout_ms}")
        await connection.execute("SET idle_in_transaction_session_timeout = 10000")
        await connection.commit()
        return connection

    async def test_connection(self) -> ConnectionTest:
        """Verify connectivity and return server/role information."""
        try:
            async with await self._connect() as connection:
                cursor = await connection.execute("SELECT current_user AS role, version() AS version")
                row = await cursor.fetchone()
                assert row is not None
                read_only = await self._is_read_only(connection)
                return ConnectionTest(
                    ok=True,
                    message="Connection successful.",
                    role=str(row["role"]),
                    server_version=str(row["version"]).split(",")[0],
                    read_only=read_only,
                )
        except psycopg.Error as exc:
            return ConnectionTest(ok=False, message=f"Connection failed: {type(exc).__name__}")

    async def _is_read_only(self, connection: psycopg.AsyncConnection[dict[str, Any]]) -> bool:
        cursor = await connection.execute(
            """
            SELECT c.rolsuper AS superuser, c.rolcreatedb AS createdb,
                   c.rolcreaterole AS createrole, c.rolcanlogin AS canlogin,
                   current_setting('transaction_read_only') AS read_only
            FROM pg_roles c WHERE c.rolname = current_user
            """
        )
        row = await cursor.fetchone()
        if row is None:
            return False
        return self._is_read_only_from_row(row)

    async def verify_read_only(self) -> None:
        """Reject superusers and write-capable roles with an actionable message."""
        async with await self._connect() as connection:
            cursor = await connection.execute(
                """
                SELECT current_user AS role, c.rolsuper, c.rolcreatedb, c.rolcreaterole,
                       current_setting('transaction_read_only') AS read_only
                FROM pg_roles c WHERE c.rolname = current_user
                """
            )
            row = await cursor.fetchone()
        if row is None or not self._is_read_only_from_row(row):
            role = str(row["role"]) if row else self.spec.username
            raise AppError(
                403,
                "role_not_read_only",
                f"Role '{role}' is not read-only. Create a NOLOGIN role with SELECT-only grants "
                f"(see docs/SECURITY.md) and grant it to the scanning login.",
            )

    def _is_read_only_from_row(self, row: dict[str, Any]) -> bool:
        return (
            not row["rolsuper"]
            and not row["rolcreatedb"]
            and not row["rolcreaterole"]
            and str(row["read_only"]).lower() == "on"
        )

    async def introspect_schema(self) -> SchemaSnapshotData:
        """Read tables, columns, indexes and foreign keys from the catalog."""
        async with await self._connect() as connection:
            columns_cursor = await connection.execute(
                """
                SELECT n.nspname AS schema_name, c.relname AS table_name, a.attname AS column_name,
                       format_type(a.atttypid, a.atttypmod) AS data_type, a.attnotnull AS not_null,
                       pg_get_expr(ad.adbin, ad.adrelid) AS column_default,
                       EXISTS (
                           SELECT 1 FROM pg_constraint p
                           WHERE p.conrelid = c.oid AND p.contype = 'p'
                             AND a.attnum = ANY(p.conkey)
                       ) AS is_pk,
                       c.reltuples::bigint AS estimated_rows
                FROM pg_class c
                JOIN pg_namespace n ON n.oid = c.relnamespace
                JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped
                LEFT JOIN pg_attrdef ad ON ad.adrelid = c.oid AND ad.adnum = a.attnum
                WHERE c.relkind IN ('r','p','v') AND n.nspname NOT IN ('pg_catalog','information_schema')
                  AND LEFT(c.relname, 3) <> 'pg_'
                ORDER BY n.nspname, c.relname, a.attnum
                """
            )
            column_rows = await columns_cursor.fetchall()
            indexes_cursor = await connection.execute(
                """
                SELECT schemaname, tablename, indexname, indexdef
                FROM pg_indexes
                WHERE schemaname NOT IN ('pg_catalog','information_schema')
                ORDER BY schemaname, tablename, indexname
                """
            )
            index_rows = await indexes_cursor.fetchall()
            fk_cursor = await connection.execute(
                """
                SELECT ns.nspname AS schema_name, cl.relname AS table_name, con.conname AS name,
                       pg_get_constraintdef(con.oid) AS definition
                FROM pg_constraint con
                JOIN pg_class cl ON cl.oid = con.conrelid
                JOIN pg_namespace ns ON ns.oid = cl.relnamespace
                WHERE con.contype = 'f' AND ns.nspname NOT IN ('pg_catalog','information_schema')
                ORDER BY ns.nspname, cl.relname, con.conname
                """
            )
            fk_rows = await fk_cursor.fetchall()

        snapshot = SchemaSnapshotData(engine="postgres", database=self.spec.database)
        tables: dict[str, TableInfo] = {}
        for row in column_rows:
            key = f"{row['schema_name']}.{row['table_name']}"
            from app.connectors.base import ColumnInfo

            column = ColumnInfo(
                name=str(row["column_name"]),
                data_type=str(row["data_type"]),
                nullable=not bool(row["not_null"]),
                is_primary_key=bool(row["is_pk"]),
                default=str(row["column_default"]) if row["column_default"] else None,
            )
            existing = tables.get(key)
            if existing is None:
                existing = TableInfo(
                    schema=str(row["schema_name"]),
                    name=str(row["table_name"]),
                    estimated_rows=max(int(row["estimated_rows"] or 0), 0),
                )
                tables[key] = existing
            tables[key] = TableInfo(
                schema=existing.schema,
                name=existing.name,
                columns=(*existing.columns, column),
                indexes=existing.indexes,
                foreign_keys=existing.foreign_keys,
                estimated_rows=existing.estimated_rows,
            )

        for row in index_rows:
            key = f"{row['schemaname']}.{row['tablename']}"
            if key not in tables:
                continue
            definition = str(row["indexdef"])
            match = _INDEX_COLUMNS.search(definition)
            columns = tuple(
                part.strip().strip('"').split("(")[0] for part in (match.group(1).split(",") if match else [])
            )
            from app.connectors.base import IndexInfo

            index = IndexInfo(
                name=str(row["indexname"]),
                table=key,
                columns=columns,
                unique="UNIQUE" in definition.upper(),
                method="gin" if " USING gin " in definition.lower() else "btree",
            )
            table = tables[key]
            tables[key] = TableInfo(
                schema=table.schema,
                name=table.name,
                columns=table.columns,
                indexes=(*table.indexes, index),
                foreign_keys=table.foreign_keys,
                estimated_rows=table.estimated_rows,
            )

        for row in fk_rows:
            key = f"{row['schema_name']}.{row['table_name']}"
            if key not in tables:
                continue
            match = _FK_PARTS.search(str(row["definition"]))
            if match is None:
                continue
            from app.connectors.base import ForeignKeyInfo

            fk = ForeignKeyInfo(
                name=str(row["name"]),
                table=key,
                columns=tuple(part.strip().strip('"') for part in match.group(1).split(",")),
                ref_table=match.group(2).strip('"'),
                ref_columns=tuple(part.strip().strip('"') for part in match.group(3).split(",")),
            )
            table = tables[key]
            tables[key] = TableInfo(
                schema=table.schema,
                name=table.name,
                columns=table.columns,
                indexes=table.indexes,
                foreign_keys=(*table.foreign_keys, fk),
                estimated_rows=table.estimated_rows,
            )

        snapshot.tables = tables
        return snapshot

    async def get_table_stats(self, schema: str, table: str) -> TableStats:
        """Read row counts, scans and vacuum metadata from PostgreSQL statistics."""
        async with await self._connect() as connection:
            cursor = await connection.execute(
                sql.SQL(
                    """
                    SELECT s.n_live_tup, s.n_dead_tup, s.seq_scan, s.seq_tup_read, s.idx_scan,
                           s.last_vacuum, s.last_analyze,
                           pg_total_relation_size(to_regclass(format('%%I.%%I', %s::text, %s::text))) AS size_bytes
                    FROM pg_stat_user_tables s
                    WHERE s.schemaname = %s AND s.relname = %s
                    """
                ),
                (schema, table, schema, table),
            )
            row = await cursor.fetchone()
        if row is None:
            return TableStats(schema=schema, table=table)
        return TableStats(
            schema=schema,
            table=table,
            row_count=int(row["n_live_tup"] or 0),
            dead_tuples=int(row["n_dead_tup"] or 0),
            seq_scan=int(row["seq_scan"] or 0),
            seq_tup_read=int(row["seq_tup_read"] or 0),
            idx_scan=int(row["idx_scan"] or 0),
            size_bytes=int(row["size_bytes"] or 0),
            last_vacuum=str(row["last_vacuum"]) if row["last_vacuum"] else None,
            last_analyze=str(row["last_analyze"]) if row["last_analyze"] else None,
        )

    async def sample_column(
        self, schema: str, table: str, column: str, limit: int, config: SampleConfig | None = None
    ) -> SampleStats:
        """Sample at most ``limit`` values and return masked aggregates only."""
        capped = max(1, min(limit, self.spec.row_limit))
        query = sql.SQL("SELECT {column} AS value FROM {table} LIMIT {limit}").format(
            column=sql.Identifier(column),
            table=sql.Identifier(schema, table),
            limit=sql.Literal(capped),
        )
        async with await self._connect() as connection:
            cursor = await connection.execute(query)
            rows = await cursor.fetchall()
        from app.services.sampling import summarize_sample

        return summarize_sample(rows, schema=schema, table=table, column=column, limit=capped, config=config)

    async def get_orphan_count(self, child_table: str, child_column: str, parent_table: str, parent_column: str) -> int:
        """Count child rows without a matching parent using a read-only anti-join."""
        child_schema, child_name = _split_qualified(child_table, self.spec.database)
        parent_schema, parent_name = _split_qualified(parent_table, child_schema)
        query = sql.SQL(
            "SELECT COUNT(*) AS orphan_count FROM {child} AS c "
            "LEFT JOIN {parent} AS p ON c.{child_column} = p.{parent_column} "
            "WHERE c.{child_column} IS NOT NULL AND p.{parent_column} IS NULL"
        ).format(
            child=sql.Identifier(child_schema, child_name),
            parent=sql.Identifier(parent_schema, parent_name),
            child_column=sql.Identifier(child_column),
            parent_column=sql.Identifier(parent_column),
        )
        async with await self._connect() as connection:
            cursor = await connection.execute(query)
            row = await cursor.fetchone()
        return int(row["orphan_count"] if row else 0)

    async def explain(self, query: str) -> ExplainResult:
        """Run EXPLAIN (without ANALYZE) on a validated SELECT statement."""
        from app.services.sql_guard import ensure_single_select

        safe_query = ensure_single_select(query)
        async with await self._connect() as connection:
            cursor = await connection.execute("EXPLAIN (COSTS ON) " + safe_query)
            rows = await cursor.fetchall()
        plan = "\n".join(str(row["QUERY PLAN"]) for row in rows)
        from app.services.explain_parser import parse_explain_text

        return parse_explain_text(plan)

    async def get_query_stats(self) -> QueryStatsResult:
        """Read normalized digests from pg_stat_statements when available."""
        async with await self._connect() as connection:
            try:
                preload = await connection.execute(
                    """
                    SELECT 1
                    FROM pg_settings
                    WHERE name = 'shared_preload_libraries' AND value LIKE '%pg_stat_statements%'
                    """
                )
                if await preload.fetchone() is None:
                    logger.info("pg_stat_statements_unavailable")
                    return QueryStatsResult(available=False, reason="pg_stat_statements_not_preloaded")
                cursor = await connection.execute(
                    """
                    SELECT pss.queryid::text AS fingerprint, pss.query, pss.calls,
                           pss.total_exec_time AS total_ms, pss.mean_exec_time AS mean_ms, pss.rows
                    FROM pg_stat_statements AS pss
                    JOIN pg_roles AS role ON role.oid = pss.userid
                    WHERE role.rolname <> current_user
                      AND pss.query ILIKE 'SELECT%'
                      AND pss.query NOT ILIKE '%pg_stat_statements%'
                      AND pss.query NOT ILIKE '%information_schema%'
                    ORDER BY pss.total_exec_time DESC LIMIT 100
                    """
                )
                rows = await cursor.fetchall()
            except psycopg.Error as exc:
                logger.info("pg_stat_statements_unavailable", extra={"error": str(exc)})
                return QueryStatsResult(available=False, reason="pg_stat_statements_unavailable")
        from app.services.sql_guard import fingerprint

        stats = tuple(
            QueryStat(
                fingerprint=fingerprint(str(row["query"]), "postgres"),
                sample_text=str(row["query"])[:500],
                calls=int(row["calls"] or 0),
                total_ms=float(row["total_ms"] or 0),
                mean_ms=float(row["mean_ms"] or 0),
                rows=int(row["rows"] or 0),
            )
            for row in rows
        )
        return QueryStatsResult(stats=stats)
