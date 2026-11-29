"""Maintenance analyzers (MNT001-MNT004)."""

from __future__ import annotations

from app.analyzers.base import Engine, FindingDraft, ScanContext, Severity, draft, register_analyzer

BOTH: frozenset[Engine] = frozenset({"postgres", "mysql"})
POSTGRES: frozenset[Engine] = frozenset({"postgres"})


def _dead_ratio(row_count: int, dead_tuples: int) -> float:
    total = row_count + dead_tuples
    return dead_tuples / total if total else 0.0


@register_analyzer
class ReclaimableSpaceAnalyzer:
    """MNT001: reclaimable space above the configured ratio."""

    rule_id = "MNT001"
    category = "maintenance"
    severity: Severity = "medium"
    supported_engines: frozenset[Engine] = BOTH

    def run(self, context: ScanContext) -> list[FindingDraft]:
        threshold = context.float_config(self.rule_id, "max_dead_ratio", 0.2)
        min_bytes = context.int_config(self.rule_id, "min_size_bytes", 10_000_000)
        findings: list[FindingDraft] = []
        for table in context.snapshot.tables.values():
            stats = context.table_stats.get(table.qualified_name)
            if stats is None or stats.size_bytes < min_bytes:
                continue
            ratio = _dead_ratio(stats.row_count, stats.dead_tuples)
            if ratio <= threshold:
                continue
            findings.append(
                draft(
                    context,
                    self.rule_id,
                    self.category,
                    self.severity,
                    table.qualified_name,
                    f"Espacio recuperable en {table.name}",
                    f"La tabla tiene un {ratio:.1%} de filas muertas sobre {stats.size_bytes} bytes estimados.",
                    "Programar VACUUM FULL o pg_repack en PostgreSQL, u OPTIMIZE TABLE en MySQL, "
                    "durante una ventana de mantenimiento.",
                    evidence={
                        "dead_tuples": stats.dead_tuples,
                        "row_count": stats.row_count,
                        "dead_ratio": round(ratio, 4),
                        "size_bytes": stats.size_bytes,
                    },
                    suggested_sql="-- Comando de mantenimiento para el DBA; no se ejecuta.\nVACUUM (ANALYZE) <tabla>;",
                )
            )
        return findings


@register_analyzer
class PostgresDeadTupleAnalyzer:
    """MNT002: PostgreSQL dead-tuple ratio above threshold."""

    rule_id = "MNT002"
    category = "maintenance"
    severity: Severity = "medium"
    supported_engines: frozenset[Engine] = POSTGRES

    def run(self, context: ScanContext) -> list[FindingDraft]:
        threshold = context.float_config(self.rule_id, "max_dead_ratio", 0.15)
        findings: list[FindingDraft] = []
        for table in context.snapshot.tables.values():
            stats = context.table_stats.get(table.qualified_name)
            if stats is None:
                continue
            ratio = _dead_ratio(stats.row_count, stats.dead_tuples)
            if ratio <= threshold:
                continue
            findings.append(
                draft(
                    context,
                    self.rule_id,
                    self.category,
                    self.severity,
                    table.qualified_name,
                    f"Acumulación de filas muertas en {table.name}",
                    f"PostgreSQL informa {stats.dead_tuples} filas muertas ({ratio:.1%}).",
                    "Ajustar autovacuum o ejecutar un vacuum dirigido después de evaluar el impacto.",
                    evidence={"live_rows": stats.row_count, "dead_rows": stats.dead_tuples},
                    suggested_sql="-- No se ejecuta automáticamente.\nVACUUM (ANALYZE) <tabla>;",
                )
            )
        return findings


@register_analyzer
class MissingVacuumAnalyzer:
    """MNT003: large PostgreSQL tables with no recorded vacuum."""

    rule_id = "MNT003"
    category = "maintenance"
    severity: Severity = "high"
    supported_engines: frozenset[Engine] = POSTGRES

    def run(self, context: ScanContext) -> list[FindingDraft]:
        min_rows = context.int_config(self.rule_id, "min_rows", 100_000)
        findings: list[FindingDraft] = []
        for table in context.snapshot.tables.values():
            stats = context.table_stats.get(table.qualified_name)
            if stats is None or stats.row_count < min_rows or stats.last_vacuum:
                continue
            findings.append(
                draft(
                    context,
                    self.rule_id,
                    self.category,
                    self.severity,
                    table.qualified_name,
                    f"Tabla grande sin vacuum registrado: {table.name}",
                    f"La tabla tiene {stats.row_count} filas y no registra vacuum previo.",
                    "Habilitar autovacuum o programar vacuum e investigar configuraciones por tabla que lo desactiven.",
                    evidence={"row_count": stats.row_count, "dead_tuples": stats.dead_tuples},
                    suggested_sql="-- No se ejecuta automáticamente.\nVACUUM (ANALYZE) <tabla>;",
                )
            )
        return findings


@register_analyzer
class StaleStatisticsAnalyzer:
    """MNT004: stale or missing optimizer statistics."""

    rule_id = "MNT004"
    category = "maintenance"
    severity: Severity = "medium"
    supported_engines: frozenset[Engine] = BOTH

    def run(self, context: ScanContext) -> list[FindingDraft]:
        min_rows = context.int_config(self.rule_id, "min_rows", 100_000)
        min_bytes = context.int_config(self.rule_id, "min_size_bytes", 10_000_000)
        findings: list[FindingDraft] = []
        for table in context.snapshot.tables.values():
            stats = context.table_stats.get(table.qualified_name)
            if stats is None or stats.row_count < min_rows or stats.size_bytes < min_bytes or stats.last_analyze:
                continue
            findings.append(
                draft(
                    context,
                    self.rule_id,
                    self.category,
                    self.severity,
                    table.qualified_name,
                    f"Estadísticas desactualizadas en {table.name}",
                    f"La tabla tiene {stats.row_count} filas y {stats.size_bytes} bytes sin analyze registrado.",
                    "Ejecutar ANALYZE en una ventana de mantenimiento y ajustar la recolección automática.",
                    evidence={"row_count": stats.row_count, "size_bytes": stats.size_bytes},
                    suggested_sql="-- No se ejecuta automáticamente.\nANALYZE <tabla>;",
                )
            )
        return findings
