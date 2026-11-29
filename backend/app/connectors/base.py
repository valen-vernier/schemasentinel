"""Connector contracts and data structures shared by both engines."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field


@dataclass(frozen=True)
class ColumnInfo:
    """Column metadata from a target schema."""

    name: str
    data_type: str
    nullable: bool
    is_primary_key: bool = False
    default: str | None = None


@dataclass(frozen=True)
class IndexInfo:
    """Index metadata from a target schema."""

    name: str
    table: str
    columns: tuple[str, ...]
    unique: bool = False
    method: str = "btree"


@dataclass(frozen=True)
class ForeignKeyInfo:
    """Foreign key metadata from a target schema."""

    name: str
    table: str
    columns: tuple[str, ...]
    ref_table: str
    ref_columns: tuple[str, ...]
    enforced: bool = True


@dataclass(frozen=True)
class TableInfo:
    """Table metadata including its columns, indexes and relationships."""

    schema: str
    name: str
    columns: tuple[ColumnInfo, ...] = ()
    indexes: tuple[IndexInfo, ...] = ()
    foreign_keys: tuple[ForeignKeyInfo, ...] = ()
    estimated_rows: int = 0

    @property
    def qualified_name(self) -> str:
        """Return ``schema.table``."""
        return f"{self.schema}.{self.name}"


@dataclass
class SchemaSnapshotData:
    """Serializable in-memory schema snapshot."""

    engine: str
    database: str
    tables: dict[str, TableInfo] = field(default_factory=dict)

    def to_json(self) -> dict[str, object]:
        """Convert to a JSON-serializable dictionary for JSONB storage."""
        return {
            "engine": self.engine,
            "database": self.database,
            "tables": {
                key: {
                    "schema": value.schema,
                    "name": value.name,
                    "estimated_rows": value.estimated_rows,
                    "columns": [asdict(column) for column in value.columns],
                    "indexes": [asdict(index) for index in value.indexes],
                    "foreign_keys": [asdict(fk) for fk in value.foreign_keys],
                }
                for key, value in self.tables.items()
            },
        }

    @classmethod
    def from_json(cls, payload: dict[str, object]) -> SchemaSnapshotData:
        """Rebuild a snapshot from stored JSONB."""
        snapshot = cls(engine=str(payload.get("engine", "")), database=str(payload.get("database", "")))
        raw_tables = payload.get("tables", {})
        if not isinstance(raw_tables, dict):
            return snapshot
        for key, raw in raw_tables.items():
            if not isinstance(raw, dict):
                continue
            columns = tuple(
                ColumnInfo(
                    name=str(column["name"]),
                    data_type=str(column["data_type"]),
                    nullable=bool(column.get("nullable", True)),
                    is_primary_key=bool(column.get("is_primary_key", False)),
                    default=column.get("default"),
                )
                for column in raw.get("columns", [])
                if isinstance(column, dict)
            )
            indexes = tuple(
                IndexInfo(
                    name=str(index["name"]),
                    table=str(index["table"]),
                    columns=tuple(str(item) for item in index.get("columns", [])),
                    unique=bool(index.get("unique", False)),
                    method=str(index.get("method", "btree")),
                )
                for index in raw.get("indexes", [])
                if isinstance(index, dict)
            )
            foreign_keys = tuple(
                ForeignKeyInfo(
                    name=str(fk["name"]),
                    table=str(fk["table"]),
                    columns=tuple(str(item) for item in fk.get("columns", [])),
                    ref_table=str(fk["ref_table"]),
                    ref_columns=tuple(str(item) for item in fk.get("ref_columns", [])),
                    enforced=bool(fk.get("enforced", True)),
                )
                for fk in raw.get("foreign_keys", [])
                if isinstance(fk, dict)
            )
            snapshot.tables[str(key)] = TableInfo(
                schema=str(raw.get("schema", "")),
                name=str(raw.get("name", "")),
                columns=columns,
                indexes=indexes,
                foreign_keys=foreign_keys,
                estimated_rows=int(raw.get("estimated_rows", 0) or 0),
            )
        return snapshot


@dataclass(frozen=True)
class ConnectionTest:
    """Result of a connectivity and role check."""

    ok: bool
    message: str
    server_version: str = ""
    role: str = ""
    read_only: bool = False


@dataclass(frozen=True)
class TableStats:
    """Runtime statistics for one table."""

    schema: str
    table: str
    row_count: int = 0
    dead_tuples: int = 0
    seq_scan: int = 0
    seq_tup_read: int = 0
    idx_scan: int = 0
    size_bytes: int = 0
    last_vacuum: str | None = None
    last_analyze: str | None = None

    @property
    def seq_scan_ratio(self) -> float:
        """Share of scans that are sequential, in the 0-1 range."""
        total = self.seq_scan + self.idx_scan
        return self.seq_scan / total if total else 0.0


@dataclass(frozen=True)
class SampleStats:
    """Aggregate statistics from a bounded sample; never contains raw values."""

    table: str
    column: str
    sampled_rows: int = 0
    null_count: int = 0
    distinct_count: int = 0
    masked_counts: dict[str, int] = field(default_factory=dict)
    pattern_counts: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class QueryStat:
    """Normalized slow-query digest."""

    fingerprint: str
    sample_text: str
    calls: int = 0
    total_ms: float = 0.0
    mean_ms: float = 0.0
    rows: int = 0


@dataclass(frozen=True)
class ExplainResult:
    """Parsed EXPLAIN output."""

    plan_text: str
    node_types: tuple[str, ...] = ()
    estimated_rows: int = 0


@dataclass(frozen=True)
class ConnectionSpec:
    """Decrypted connection parameters for a target database."""

    engine: str
    host: str
    port: int
    database: str
    username: str
    password: str
    ssl_mode: str = "require"
    statement_timeout_ms: int = 5000
    row_limit: int = 100


class DatabaseConnector(ABC):
    """Abstract read-only connector implemented for PostgreSQL and MySQL."""

    def __init__(self, spec: ConnectionSpec) -> None:
        self.spec = spec

    @abstractmethod
    async def test_connection(self) -> ConnectionTest:
        """Connect, read the server version and check the effective role."""

    @abstractmethod
    async def verify_read_only(self) -> None:
        """Raise ``AppError`` when the role can write to the target database."""

    @abstractmethod
    async def introspect_schema(self) -> SchemaSnapshotData:
        """Return catalog metadata for the target database."""

    @abstractmethod
    async def get_table_stats(self, schema: str, table: str) -> TableStats:
        """Return runtime statistics for a table."""

    @abstractmethod
    async def sample_column(self, schema: str, table: str, column: str, limit: int) -> SampleStats:
        """Sample at most ``limit`` rows and return aggregate/masked statistics only."""

    @abstractmethod
    async def explain(self, query: str) -> ExplainResult:
        """Run EXPLAIN (never ANALYZE) on a caller-provided SELECT."""

    @abstractmethod
    async def get_query_stats(self) -> list[QueryStat]:
        """Return slow query digests from engine statistics."""
