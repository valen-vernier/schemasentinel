"""Index design analyzers (IDX001-IDX005)."""

from __future__ import annotations

from app.analyzers.base import Engine, FindingDraft, ScanContext, Severity, draft, register_analyzer

BOTH: frozenset[Engine] = frozenset({"postgres", "mysql"})


def _indexed_prefixes(table_columns: tuple[str, ...]) -> set[str]:
    return {column.lower() for column in table_columns}


@register_analyzer
class ForeignKeyIndexAnalyzer:
    """IDX001: foreign key columns without a leading-column supporting index."""

    rule_id = "IDX001"
    category = "indexes"
    severity: Severity = "high"
    supported_engines: frozenset[Engine] = BOTH

    def run(self, context: ScanContext) -> list[FindingDraft]:
        findings: list[FindingDraft] = []
        for table in context.snapshot.tables.values():
            prefixes = {index.columns[0].lower() for index in table.indexes if index.columns}
            for fk in table.foreign_keys:
                if fk.columns and fk.columns[0].lower() in prefixes:
                    continue
                findings.append(
                    draft(
                        context,
                        self.rule_id,
                        self.category,
                        self.severity,
                        table.qualified_name,
                        f"Clave foránea sin índice: {fk.name}",
                        f"La columna '{fk.columns[0] if fk.columns else ''}' de {table.qualified_name} "
                        f"no es el prefijo de ningún índice, por lo que eliminaciones y uniones en "
                        f"{fk.ref_table} pueden recorrer la tabla completa.",
                        "Crear un índice de soporte sobre la columna de la clave foránea después de "
                        "validar el volumen de escritura y los planes de consulta.",
                        evidence={
                            "constraint": fk.name,
                            "columns": list(fk.columns),
                            "referenced_table": fk.ref_table,
                            "estimated_rows": table.estimated_rows,
                        },
                        suggested_sql=(
                            f"-- Revisar con el DBA; no se ejecuta automáticamente.\n"
                            f"CREATE INDEX CONCURRENTLY ix_{table.name}_{fk.columns[0]} "
                            f"ON {table.qualified_name} ({fk.columns[0]});"
                            if fk.columns
                            else None
                        ),
                    )
                )
        return findings


@register_analyzer
class DuplicateIndexAnalyzer:
    """IDX002: duplicate or prefix-overlapping indexes."""

    rule_id = "IDX002"
    category = "indexes"
    severity: Severity = "medium"
    supported_engines: frozenset[Engine] = BOTH

    def run(self, context: ScanContext) -> list[FindingDraft]:
        findings: list[FindingDraft] = []
        for table in context.snapshot.tables.values():
            indexes = list(table.indexes)
            for position, index in enumerate(indexes):
                for other in indexes[position + 1 :]:
                    first, second = index.columns, other.columns
                    if not first or not second:
                        continue
                    prefix = first[: min(len(first), len(second))] == second[: min(len(first), len(second))]
                    if not prefix:
                        continue
                    findings.append(
                        draft(
                            context,
                            self.rule_id,
                            self.category,
                            self.severity,
                            table.qualified_name,
                            f"Índices redundantes: {index.name} y {other.name}",
                            "Ambos índices comparten el mismo prefijo de columnas, lo que duplica el "
                            "costo de mantenimiento sin aportar selectividad adicional.",
                            "Conservar el índice más útil y más amplio, manteniendo la restricción de "
                            "unicidad si alguno la introduce.",
                            evidence={
                                "indexes": [index.name, other.name],
                                "columns": list(first),
                                "other_columns": list(second),
                                "unique": [index.unique, other.unique],
                            },
                            suggested_sql=(f"-- Confirmar con el DBA antes de eliminar.\nDROP INDEX {other.name};"),
                        )
                    )
        return findings


@register_analyzer
class UnusedIndexAnalyzer:
    """IDX003: indexes with near-zero scans supplied by engine usage counters."""

    rule_id = "IDX003"
    category = "indexes"
    severity: Severity = "medium"
    supported_engines: frozenset[Engine] = BOTH

    def run(self, context: ScanContext) -> list[FindingDraft]:
        threshold = context.int_config(self.rule_id, "max_scans", 5)
        findings: list[FindingDraft] = []
        for table in context.snapshot.tables.values():
            for index in table.indexes:
                usage = context.index_usage.get((table.qualified_name, index.name))
                if usage is None or usage > threshold:
                    continue
                findings.append(
                    draft(
                        context,
                        self.rule_id,
                        self.category,
                        self.severity,
                        f"{table.qualified_name}.{index.name}",
                        f"Índice sin uso: {index.name}",
                        f"El índice registró {usage} búsquedas en la ventana observada mientras la "
                        f"tabla recibe escrituras, por lo que solo aporta costo de mantenimiento.",
                        "Descartar consultas estacionales o de reportes antes de eliminar el índice.",
                        evidence={"scans": usage, "index_columns": list(index.columns)},
                        suggested_sql=f"-- Revisar con el DBA.\nDROP INDEX {index.name};",
                    )
                )
        return findings


@register_analyzer
class SequentialScanAnalyzer:
    """IDX004: high sequential-scan ratio on large tables."""

    rule_id = "IDX004"
    category = "indexes"
    severity: Severity = "high"
    supported_engines: frozenset[Engine] = BOTH

    def run(self, context: ScanContext) -> list[FindingDraft]:
        min_rows = context.int_config(self.rule_id, "min_rows", 10_000)
        ratio = context.float_config(self.rule_id, "min_seq_scan_ratio", 0.8)
        findings: list[FindingDraft] = []
        for table in context.snapshot.tables.values():
            stats = context.table_stats.get(table.qualified_name)
            if stats is None or stats.row_count < min_rows or stats.seq_scan_ratio < ratio:
                continue
            findings.append(
                draft(
                    context,
                    self.rule_id,
                    self.category,
                    self.severity,
                    table.qualified_name,
                    f"Alto porcentaje de escaneos secuenciales en {table.name}",
                    f"La tabla tiene {stats.row_count} filas estimadas y el "
                    f"{stats.seq_scan_ratio:.0%} de sus lecturas son secuenciales.",
                    "Analizar los filtros y uniones dominantes y crear un índice compuesto acorde, "
                    "o evaluar particionamiento por rango.",
                    evidence={
                        "estimated_rows": stats.row_count,
                        "seq_scan": stats.seq_scan,
                        "idx_scan": stats.idx_scan,
                        "seq_scan_ratio": stats.seq_scan_ratio,
                    },
                    suggested_sql=(
                        f"-- Revisar predicate dominante antes de crear.\n"
                        f"CREATE INDEX CONCURRENTLY ix_{table.name}_filter "
                        f"ON {table.qualified_name} (<columna_de_filtro>);"
                    ),
                )
            )
        return findings


@register_analyzer
class MissingPrimaryKeyAnalyzer:
    """IDX005: tables without a primary key or equivalent unique key."""

    rule_id = "IDX005"
    category = "indexes"
    severity: Severity = "high"
    supported_engines: frozenset[Engine] = BOTH

    def run(self, context: ScanContext) -> list[FindingDraft]:
        findings: list[FindingDraft] = []
        for table in context.snapshot.tables.values():
            has_pk = any(column.is_primary_key for column in table.columns)
            has_unique_not_null = any(
                index.unique
                and len(index.columns) == 1
                and any(
                    column.name.lower() == index.columns[0].lower() and not column.nullable for column in table.columns
                )
                for index in table.indexes
            )
            if has_pk or has_unique_not_null:
                continue
            findings.append(
                draft(
                    context,
                    self.rule_id,
                    self.category,
                    self.severity,
                    table.qualified_name,
                    f"Tabla sin clave primaria: {table.name}",
                    "La tabla no tiene una clave primaria ni una columna única no nula equivalente; "
                    "esto dificulta la identificación de filas y la replicación.",
                    "Definir una clave primaria estable; usar una clave sustituta cuando no exista "
                    "una clave natural confiable.",
                    evidence={"columns": [column.name for column in table.columns]},
                    suggested_sql=(
                        f"-- Limpiar duplicados y nulos antes de aplicar.\n"
                        f"ALTER TABLE {table.qualified_name} ADD CONSTRAINT pk_{table.name} "
                        f"PRIMARY KEY (<columna>);"
                    ),
                )
            )
        return findings
