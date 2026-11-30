"""Validators that turn quality-rule counters into advisory findings."""

from __future__ import annotations

from app.analyzers.base import FindingDraft, MetricSnapshot, QualityRuleSpec, ScanContext, Severity, draft
from app.connectors.base import SampleStats, TableStats

_RULE_SEVERITY: dict[str, Severity] = {
    "null_ratio": "medium",
    "duplicates": "high",
    "orphans": "high",
    "range": "high",
    "format": "medium",
    "outliers": "low",
    "cardinality": "low",
}
_FORMAT_RULE_ID = {
    "email": "DQ005",
    "cuil": "DQ006",
    "dni": "DQ007",
    "phone": "DQ008",
}
_FORMAT_PATTERN = {
    "email": "email",
    "cuil": "cuit_valid",
    "dni": "dni",
    "phone": "phone",
}


def _count(config: dict[str, object], key: str, default: int) -> int:
    value = config.get(key, default)
    return value if isinstance(value, int) and not isinstance(value, bool) else default


def _ratio(config: dict[str, object], key: str, default: float) -> float:
    value = config.get(key, default)
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else default


def _text(config: dict[str, object], key: str, default: str = "") -> str:
    value = config.get(key, default)
    return value if isinstance(value, str) else default


def _rule_sample(rule: QualityRuleSpec, samples: dict[tuple[str, str], SampleStats]) -> SampleStats | None:
    """Find the sampled column that backs one configured rule."""
    column = rule.config.get("column")
    if not isinstance(column, str):
        columns = rule.config.get("columns")
        column = str(columns[0]) if isinstance(columns, list) and columns else ""
    return samples.get((rule.object_ref, column)) if column else None


def _invalid_count(rule: QualityRuleSpec, sample: SampleStats | None) -> int:
    """Derive invalid-value count from masked sample aggregates only."""
    if sample is None:
        return 0
    if rule.rule_kind == "format":
        expected = str(rule.config.get("expected", ""))
        valid = sample.pattern_counts.get(_FORMAT_PATTERN.get(expected, ""), 0)
        return max(0, sample.sampled_rows - sample.null_count - valid)
    return 0


def build_quality_metrics(
    rules: tuple[QualityRuleSpec, ...],
    samples: dict[tuple[str, str], SampleStats],
    table_stats: dict[str, TableStats],
    quality_evidence: dict[str, dict[str, object]] | None = None,
) -> dict[str, MetricSnapshot]:
    """Build aggregate metrics for configured rules from bounded snapshots."""
    result: dict[str, MetricSnapshot] = {}
    evidence = quality_evidence or {}
    for rule in rules:
        if not rule.enabled:
            continue
        sample = _rule_sample(rule, samples)
        total_rows = sample.sampled_rows if sample is not None else 0
        if not total_rows:
            stats = table_stats.get(rule.object_ref)
            total_rows = stats.row_count if stats is not None else 0
        duplicate_groups = sum(1 for count in sample.masked_counts.values() if count > 1) if sample is not None else 0
        if rule.rule_kind == "range":
            invalid_count = sample.range_violations if sample is not None else 0
        elif rule.rule_kind == "outliers":
            invalid_count = sample.outlier_count if sample is not None else 0
        else:
            invalid_count = _invalid_count(rule, sample)
        orphan_count = evidence.get(rule.object_ref, {}).get("orphan_count", 0)
        result[rule.name] = MetricSnapshot(
            object_ref=rule.object_ref,
            total_rows=total_rows,
            null_count=sample.null_count if sample is not None else 0,
            distinct_count=sample.distinct_count if sample is not None else 0,
            duplicate_groups=duplicate_groups if rule.rule_kind == "duplicates" else 0,
            orphan_count=orphan_count if isinstance(orphan_count, int) else 0,
            invalid_count=invalid_count,
            quantiles=sample.quantiles if sample is not None else {},
            sample=sample,
        )
    return result


def _metric_id(rule: QualityRuleSpec) -> str:
    columns = rule.config.get("columns")
    if isinstance(columns, list) and columns:
        return f"{rule.object_ref}.{','.join(str(column) for column in columns)}"
    column = rule.config.get("column")
    return f"{rule.object_ref}.{column}" if isinstance(column, str) else rule.object_ref


def validate_rule(context: ScanContext, rule: QualityRuleSpec, metrics: MetricSnapshot | None) -> list[FindingDraft]:
    """Validate one configured rule against aggregate metrics."""
    if not rule.enabled or not context.enabled(rule.rule_id_for_settings()):
        return []
    if metrics is None:
        return []
    config = rule.config
    kind = rule.rule_kind
    object_ref = rule.object_ref
    base_evidence: dict[str, object] = {
        "rule": rule.name,
        "total_rows": metrics.total_rows,
    }
    if metrics.sample is not None:
        base_evidence["masked_examples"] = dict(list(metrics.sample.masked_counts.items())[:5])

    if kind == "null_ratio":
        threshold = _ratio(config, "max_null_ratio", 0.05)
        observed = metrics.null_count / metrics.total_rows if metrics.total_rows else 0.0
        if observed <= threshold:
            return []
        return [
            draft(
                context,
                "DQ001",
                "data_quality",
                _RULE_SEVERITY[kind],
                _metric_id(rule),
                f"Proporción de nulos excedida: {_text(config, 'column')}",
                f"Se observó un {observed:.1%} de nulos con un límite configurado del {threshold:.1%}.",
                "Corregir la validación de ingesta o documentar la columna como opcional.",
                evidence={**base_evidence, "null_count": metrics.null_count, "threshold": threshold},
            )
        ]

    if kind == "duplicates":
        maximum = _count(config, "max_duplicate_groups", 0)
        if metrics.duplicate_groups <= maximum:
            return []
        columns = config.get("columns")
        column_names = [str(column) for column in columns] if isinstance(columns, list) else []
        return [
            draft(
                context,
                "DQ002",
                "data_quality",
                _RULE_SEVERITY[kind],
                _metric_id(rule),
                f"Claves candidatas duplicadas en {object_ref}",
                f"Se detectaron {metrics.duplicate_groups} grupos duplicados por encima del límite {maximum}.",
                "Depurar duplicados y aplicar una restricción de unicidad sobre la clave candidata.",
                evidence={**base_evidence, "duplicate_groups": metrics.duplicate_groups},
                suggested_sql=(
                    "-- Revisar duplicados antes de aplicar; no se ejecuta.\n"
                    f"ALTER TABLE {object_ref} ADD CONSTRAINT uq_{object_ref.split('.')[-1]} "
                    f"UNIQUE ({', '.join(column_names)});"
                ),
            )
        ]

    if kind == "orphans":
        maximum = _count(config, "max_orphans", 0)
        if metrics.orphan_count <= maximum:
            return []
        return [
            draft(
                context,
                "DQ003",
                "data_quality",
                _RULE_SEVERITY[kind],
                object_ref,
                f"Filas huérfanas en {object_ref}",
                f"Se detectaron {metrics.orphan_count} filas hijas sin padre, por encima del límite {maximum}.",
                "Reparar o archivar las filas huérfanas y enforzar la relación con una clave foránea.",
                evidence={
                    **base_evidence,
                    "orphan_count": metrics.orphan_count,
                    "child_column": _text(config, "child_column"),
                    "parent_table": _text(config, "parent_table"),
                },
                suggested_sql=(
                    "-- Limpiar huérfanos antes de aplicar; no se ejecuta.\n"
                    f"ALTER TABLE {object_ref} ADD CONSTRAINT fk_{object_ref.split('.')[-1]} "
                    f"FOREIGN KEY ({_text(config, 'child_column')}) "
                    f"REFERENCES {_text(config, 'parent_table')} ({_text(config, 'parent_column')});"
                ),
            )
        ]

    if kind == "range":
        maximum = _count(config, "max_violations", 0)
        if metrics.invalid_count <= maximum:
            return []
        return [
            draft(
                context,
                "DQ004",
                "data_quality",
                _RULE_SEVERITY[kind],
                _metric_id(rule),
                f"Valores fuera de rango: {_text(config, 'column')}",
                f"Se detectaron {metrics.invalid_count} valores fuera de los límites configurados.",
                "Rechazar o ajustar los valores inválidos en la ingesta y agregar una restricción CHECK.",
                evidence={
                    **base_evidence,
                    "violations": metrics.invalid_count,
                    "minimum": config.get("minimum"),
                    "maximum": config.get("maximum"),
                    "bounded_quantiles": metrics.quantiles,
                },
                suggested_sql=(
                    "-- Validar límites antes de aplicar; no se ejecuta.\n"
                    f"ALTER TABLE {object_ref} ADD CONSTRAINT ck_{_text(config, 'column')} "
                    f"CHECK ({_text(config, 'column')} IS NULL);"
                ),
            )
        ]

    if kind == "format":
        expected = _text(config, "expected")
        threshold = _ratio(config, "max_invalid_ratio", 0.05)
        observed = metrics.invalid_count / metrics.total_rows if metrics.total_rows else 0.0
        if observed <= threshold:
            return []
        rule_id = _FORMAT_RULE_ID.get(expected, "DQ005")
        return [
            draft(
                context,
                rule_id,
                "data_quality",
                _RULE_SEVERITY[kind],
                _metric_id(rule),
                f"Formato inválido en {_text(config, 'column')}",
                f"El {observed:.1%} de los valores no cumple el formato '{expected}' configurado.",
                "Validar el formato en la ingesta y aislar los valores inválidos para su revisión.",
                evidence={**base_evidence, "invalid_ratio": round(observed, 4), "expected": expected},
            )
        ]

    if kind == "outliers":
        if metrics.invalid_count <= _count(config, "max_outliers", 0):
            return []
        quantiles = metrics.quantiles
        return [
            draft(
                context,
                "DQ009",
                "data_quality",
                _RULE_SEVERITY[kind],
                _metric_id(rule),
                f"Valores atípicos en {_text(config, 'column')}",
                f"Se detectaron {metrics.invalid_count} valores atípicos con el método "
                f"'{_text(config, 'method', 'iqr')}'.",
                "Revisar el contexto de negocio antes de actuar; no eliminar valores atípicos automáticamente.",
                evidence={**base_evidence, "outliers": metrics.invalid_count, "quantiles": quantiles},
            )
        ]

    if kind == "cardinality":
        distinct_ratio = metrics.distinct_count / metrics.total_rows if metrics.total_rows else 0.0
        findings: list[FindingDraft] = []
        distinct_min = config.get("min_distinct_ratio")
        distinct_max = config.get("max_distinct_ratio")
        if isinstance(distinct_max, (int, float)) and distinct_ratio <= float(distinct_max):
            findings.append(
                draft(
                    context,
                    "DQ010",
                    "data_quality",
                    _RULE_SEVERITY[kind],
                    _metric_id(rule),
                    f"Poca variedad en {_text(config, 'column')}",
                    f"La columna tiene {metrics.distinct_count} valores distintos sobre "
                    f"{metrics.total_rows} filas ({distinct_ratio:.1%}).",
                    "Evaluar una tabla de catálogo o enum, o confirmar la semántica del indicador.",
                    evidence={**base_evidence, "distinct_ratio": round(distinct_ratio, 4)},
                )
            )
        if isinstance(distinct_min, (int, float)) and distinct_ratio >= float(distinct_min):
            findings.append(
                draft(
                    context,
                    "DQ011",
                    "data_quality",
                    _RULE_SEVERITY[kind],
                    _metric_id(rule),
                    f"Casi unicidad en {_text(config, 'column')}",
                    f"La columna se comporta casi como identificador ({distinct_ratio:.1%} de valores distintos).",
                    "Revisar si hay texto libre filtrado en un campo categórico y normalizarlo.",
                    evidence={**base_evidence, "distinct_ratio": round(distinct_ratio, 4)},
                )
            )
        return findings

    return []
