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
    """Serializable in-memory schema snapshot including bounded runtime evidence."""

    engine: str
    database: str
    tables: dict[str, TableInfo] = field(default_factory=dict)
    table_stats: dict[str, TableStats] = field(default_factory=dict)
    samples: dict[str, SampleStats] = field(default_factory=dict)
    query_stats: tuple[QueryStat, ...] = ()
    query_stats_available: bool = True
    query_stats_reason: str = ""
    explain_plans: tuple[ExplainResult, ...] = ()
    quality_evidence: dict[str, dict[str, object]] = field(default_factory=dict)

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
            "runtime": {
                "table_stats": {key: asdict(value) for key, value in self.table_stats.items()},
                "samples": {key: asdict(value) for key, value in self.samples.items()},
                "query_stats": [asdict(value) for value in self.query_stats],
                "query_stats_available": self.query_stats_available,
                "query_stats_reason": self.query_stats_reason,
                "explain_plans": [asdict(value) for value in self.explain_plans],
                "quality_evidence": {key: dict(value) for key, value in self.quality_evidence.items()},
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
        runtime = payload.get("runtime")
        if isinstance(runtime, dict):
            stats = runtime.get("table_stats")
            if isinstance(stats, dict):
                snapshot.table_stats = {
                    str(key): _table_stats_from(value) for key, value in stats.items() if isinstance(value, dict)
                }
            samples = runtime.get("samples")
            if isinstance(samples, dict):
                snapshot.samples = {
                    str(key): _sample_stats_from(value) for key, value in samples.items() if isinstance(value, dict)
                }
            queries = runtime.get("query_stats")
            if isinstance(queries, list):
                snapshot.query_stats = tuple(_query_stat_from(value) for value in queries if isinstance(value, dict))
            snapshot.query_stats_available = bool(runtime.get("query_stats_available", True))
            snapshot.query_stats_reason = str(runtime.get("query_stats_reason", ""))
            plans = runtime.get("explain_plans")
            if isinstance(plans, list):
                snapshot.explain_plans = tuple(
                    _explain_result_from(value) for value in plans if isinstance(value, dict)
                )
            evidence = runtime.get("quality_evidence")
            if isinstance(evidence, dict):
                snapshot.quality_evidence = {
                    str(key): dict(value) for key, value in evidence.items() if isinstance(value, dict)
                }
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
class SampleConfig:
    """Rule-specific aggregate evidence requested during bounded sampling."""

    minimum: float | None = None
    maximum: float | None = None
    outlier_method: str = "iqr"
    outlier_factor: float = 1.5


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
    quantiles: dict[str, float] = field(default_factory=dict)
    range_violations: int = 0
    outlier_count: int = 0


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
class QueryStatsResult:
    """Query digest evidence plus explicit availability metadata."""

    stats: tuple[QueryStat, ...] = ()
    available: bool = True
    reason: str = ""


@dataclass(frozen=True)
class ExplainResult:
    """Parsed EXPLAIN output."""

    plan_text: str
    node_types: tuple[str, ...] = ()
    estimated_rows: int = 0


def _as_int(value: object) -> int:
    """Coerce a JSON scalar to int without accepting booleans."""
    if isinstance(value, bool):
        return 0
    if isinstance(value, (int, float, str)):
        return int(value)
    return 0


def _as_float(value: object) -> float:
    """Coerce a JSON scalar to float without accepting booleans."""
    if isinstance(value, bool):
        return 0.0
    if isinstance(value, (int, float, str)):
        return float(value)
    return 0.0


def _table_stats_from(raw: dict[str, object]) -> TableStats:
    """Rebuild table statistics from stored JSON."""
    return TableStats(
        schema=str(raw.get("schema", "")),
        table=str(raw.get("table", "")),
        row_count=_as_int(raw.get("row_count")),
        dead_tuples=_as_int(raw.get("dead_tuples")),
        seq_scan=_as_int(raw.get("seq_scan")),
        seq_tup_read=_as_int(raw.get("seq_tup_read")),
        idx_scan=_as_int(raw.get("idx_scan")),
        size_bytes=_as_int(raw.get("size_bytes")),
        last_vacuum=str(raw["last_vacuum"]) if raw.get("last_vacuum") else None,
        last_analyze=str(raw["last_analyze"]) if raw.get("last_analyze") else None,
    )


def _sample_stats_from(raw: dict[str, object]) -> SampleStats:
    """Rebuild aggregate sample statistics from stored JSON."""
    masked = raw.get("masked_counts")
    patterns = raw.get("pattern_counts")
    quantiles = raw.get("quantiles")
    restored_quantiles = (
        {str(key): _as_float(value) for key, value in quantiles.items()} if isinstance(quantiles, dict) else {}
    )
    return SampleStats(
        table=str(raw.get("table", "")),
        column=str(raw.get("column", "")),
        sampled_rows=_as_int(raw.get("sampled_rows")),
        null_count=_as_int(raw.get("null_count")),
        distinct_count=_as_int(raw.get("distinct_count")),
        masked_counts={str(key): _as_int(value) for key, value in masked.items()} if isinstance(masked, dict) else {},
        pattern_counts={str(key): _as_int(value) for key, value in patterns.items()}
        if isinstance(patterns, dict)
        else {},
        quantiles=restored_quantiles,
        range_violations=_as_int(raw.get("range_violations")),
        outlier_count=_as_int(raw.get("outlier_count")),
    )


def _query_stat_from(raw: dict[str, object]) -> QueryStat:
    """Rebuild a normalized query statistic from stored JSON."""
    return QueryStat(
        fingerprint=str(raw.get("fingerprint", "")),
        sample_text=str(raw.get("sample_text", "")),
        calls=_as_int(raw.get("calls")),
        total_ms=_as_float(raw.get("total_ms")),
        mean_ms=_as_float(raw.get("mean_ms")),
        rows=_as_int(raw.get("rows")),
    )


def _explain_result_from(raw: dict[str, object]) -> ExplainResult:
    """Rebuild a parsed EXPLAIN result from stored JSON."""
    nodes = raw.get("node_types")
    return ExplainResult(
        plan_text=str(raw.get("plan_text", "")),
        node_types=tuple(str(item) for item in nodes) if isinstance(nodes, (list, tuple)) else (),
        estimated_rows=_as_int(raw.get("estimated_rows")),
    )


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
    async def sample_column(
        self, schema: str, table: str, column: str, limit: int, config: SampleConfig | None = None
    ) -> SampleStats:
        """Sample at most ``limit`` rows and return aggregate/masked statistics only."""

    async def get_orphan_count(self, child_table: str, child_column: str, parent_table: str, parent_column: str) -> int:
        """Return rows in the child table without a matching parent row."""
        return 0

    @abstractmethod
    async def explain(self, query: str) -> ExplainResult:
        """Run EXPLAIN (never ANALYZE) on a caller-provided SELECT."""

    @abstractmethod
    async def get_query_stats(self) -> QueryStatsResult:
        """Return slow query digests with explicit availability metadata."""
