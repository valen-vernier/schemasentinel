"""Performance analyzers (PERF001-PERF005)."""

from __future__ import annotations

from collections.abc import Sequence

from app.analyzers.base import Engine, FindingDraft, ScanContext, Severity, draft, register_analyzer
from app.connectors.base import QueryStat

BOTH: frozenset[Engine] = frozenset({"postgres", "mysql"})
DEFAULT_QUERY_STATS_TOP_N = 12


def ranked_query_stats(context: ScanContext, rule_id: str) -> Sequence[QueryStat]:
    """Group digests by normalized fingerprint and return the costliest bounded set."""
    grouped: dict[str, QueryStat] = {}
    for stat in context.query_stats:
        current = grouped.get(stat.fingerprint)
        if current is None:
            grouped[stat.fingerprint] = stat
            continue
        calls = current.calls + stat.calls
        total_ms = current.total_ms + stat.total_ms
        grouped[stat.fingerprint] = QueryStat(
            fingerprint=stat.fingerprint,
            sample_text=current.sample_text,
            calls=calls,
            total_ms=total_ms,
            mean_ms=total_ms / calls if calls else 0.0,
            rows=current.rows + stat.rows,
        )
    limit = context.int_config(rule_id, "top_n", DEFAULT_QUERY_STATS_TOP_N)
    if limit <= 0:
        return ()
    ordered = sorted(grouped.values(), key=lambda item: (-item.total_ms, item.fingerprint))
    return ordered[:limit]


@register_analyzer
class SlowQueryAnalyzer:
    """PERF001: digest statements above the configured mean duration."""

    rule_id = "PERF001"
    category = "performance"
    severity: Severity = "medium"
    supported_engines: frozenset[Engine] = BOTH

    def run(self, context: ScanContext) -> list[FindingDraft]:
        threshold = context.float_config(self.rule_id, "mean_ms", 200.0)
        findings: list[FindingDraft] = []
        for stat in ranked_query_stats(context, self.rule_id):
            if stat.mean_ms < threshold:
                continue
            findings.append(
                draft(
                    context,
                    self.rule_id,
                    self.category,
                    self.severity,
                    f"{context.snapshot.database}.{stat.fingerprint[:12]}",
                    "Consulta lenta detectada",
                    f"La huella {stat.fingerprint[:12]} tiene una duración media de {stat.mean_ms:.0f} ms "
                    f"sobre {stat.calls} ejecuciones.",
                    "Analizar primero las huellas más costosas y agregar índices o reescribir la consulta.",
                    evidence={
                        "fingerprint": stat.fingerprint,
                        "mean_ms": stat.mean_ms,
                        "calls": stat.calls,
                        "digest_source": context.snapshot.engine,
                    },
                    suggested_sql="-- Índice o reescritura sugerida; no se ejecuta.\n-- Revisar plan antes de aplicar.",
                )
            )
        return findings


@register_analyzer
class LiteralVariantAnalyzer:
    """PERF002: many literal variants of the same normalized statement."""

    rule_id = "PERF002"
    category = "performance"
    severity: Severity = "low"
    supported_engines: frozenset[Engine] = BOTH

    def run(self, context: ScanContext) -> list[FindingDraft]:
        threshold = context.int_config(self.rule_id, "min_variants", 20)
        findings: list[FindingDraft] = []
        for stat in ranked_query_stats(context, self.rule_id):
            if stat.calls < threshold:
                continue
            findings.append(
                draft(
                    context,
                    self.rule_id,
                    self.category,
                    self.severity,
                    f"{context.snapshot.database}.{stat.fingerprint[:12]}",
                    "Variantes de literales en una misma consulta",
                    f"La misma huella aparece con {stat.calls} ejecuciones normalizadas, lo que "
                    "sugiere consultas construidas por concatenación.",
                    "Parametrizar la consulta y reutilizar sentencias preparadas.",
                    evidence={
                        "fingerprint": stat.fingerprint,
                        "variants": stat.calls,
                        "template_excerpt": stat.sample_text[:120],
                    },
                )
            )
        return findings


@register_analyzer
class SequentialScanPlanAnalyzer:
    """PERF003: sequential scan nodes on large estimated row counts."""

    rule_id = "PERF003"
    category = "performance"
    severity: Severity = "high"
    supported_engines: frozenset[Engine] = BOTH

    def run(self, context: ScanContext) -> list[FindingDraft]:
        min_rows = context.int_config(self.rule_id, "min_rows", 1_000)
        findings: list[FindingDraft] = []
        for plan in context.explain_plans:
            if "Seq Scan" not in plan.node_types or plan.estimated_rows < min_rows:
                continue
            findings.append(
                draft(
                    context,
                    self.rule_id,
                    self.category,
                    self.severity,
                    context.snapshot.database,
                    "Escaneo secuencial sobre tabla grande",
                    f"El plan estima {plan.estimated_rows} filas en un nodo Seq Scan, lo que probablemente "
                    "requiera un índice sobre el predicado dominante.",
                    "Crear un índice que soporte el filtro o ajustar la consulta para usar una clave existente.",
                    evidence={
                        "node_types": list(plan.node_types),
                        "estimated_rows": plan.estimated_rows,
                        "plan_excerpt": plan.plan_text[:300],
                    },
                    suggested_sql="-- Índice según predicado real; no se ejecuta.\nCREATE INDEX ...;",
                )
            )
        return findings


@register_analyzer
class SortPlanAnalyzer:
    """PERF004: sort nodes with large estimated row counts."""

    rule_id = "PERF004"
    category = "performance"
    severity: Severity = "medium"
    supported_engines: frozenset[Engine] = BOTH

    def run(self, context: ScanContext) -> list[FindingDraft]:
        min_rows = context.int_config(self.rule_id, "min_rows", 1_000)
        findings: list[FindingDraft] = []
        for plan in context.explain_plans:
            nodes = [node for node in plan.node_types if "Sort" in node]
            if not nodes or plan.estimated_rows < min_rows:
                continue
            findings.append(
                draft(
                    context,
                    self.rule_id,
                    self.category,
                    self.severity,
                    context.snapshot.database,
                    "Ordenamiento costoso en el plan",
                    f"El plan incluye {', '.join(nodes)} sobre {plan.estimated_rows} filas estimadas.",
                    "Agregar un índice que cubra el prefijo de ORDER BY o usar paginación por clave.",
                    evidence={"nodes": nodes, "estimated_rows": plan.estimated_rows},
                    suggested_sql="-- Índice compuesto según ORDER BY; no se ejecuta.\nCREATE INDEX ...;",
                )
            )
        return findings


@register_analyzer
class NestedLoopPlanAnalyzer:
    """PERF005: nested-loop joins over large row estimates."""

    rule_id = "PERF005"
    category = "performance"
    severity: Severity = "high"
    supported_engines: frozenset[Engine] = BOTH

    def run(self, context: ScanContext) -> list[FindingDraft]:
        min_rows = context.int_config(self.rule_id, "min_rows", 1_000)
        findings: list[FindingDraft] = []
        for plan in context.explain_plans:
            nodes = [node for node in plan.node_types if "Nested Loop" in node]
            if not nodes or plan.estimated_rows < min_rows:
                continue
            findings.append(
                draft(
                    context,
                    self.rule_id,
                    self.category,
                    self.severity,
                    context.snapshot.database,
                    "Unión anidada con estimaciones grandes",
                    f"El plan contiene {', '.join(nodes)} con {plan.estimated_rows} filas estimadas.",
                    "Agregar un índice de búsqueda en la tabla interna, reescribir la unión o actualizar estadísticas.",
                    evidence={"nodes": nodes, "estimated_rows": plan.estimated_rows},
                    suggested_sql="-- Revisar índice interno y ANALYZE; no se ejecuta.\nANALYZE <tabla>;",
                )
            )
        return findings
