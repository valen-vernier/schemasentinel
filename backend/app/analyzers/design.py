"""Schema design and normalization analyzers (DSN001-DSN009)."""

from __future__ import annotations

import re
from collections import defaultdict

from app.analyzers.base import Engine, FindingDraft, ScanContext, Severity, draft, register_analyzer

BOTH: frozenset[Engine] = frozenset({"postgres", "mysql"})
_LIST_NAMES = ("tag", "phone", "email", "code", "role", "item", "category", "valor", "codigo", "etiqueta")
_MONEY_NAMES = ("price", "amount", "total", "cost", "salary", "precio", "importe", "monto", "costo")
_DATE_NAMES = ("date", "fecha", "created_at", "updated_at")
_AUDIT_NAMES = ("created_at", "updated_at", "fecha_creacion", "fecha_actualizacion")
_NUMBERED = re.compile(r"^(.*?)[_-]?\d+$")
_CAMEL = re.compile(r"^[a-z]+(?:[A-Z][a-zA-Z]*)+$")
_SNAKE = re.compile(r"^[a-z][a-z0-9]*(?:_[a-z0-9]+)+$")


def _ratio(matched: int, total: int) -> float:
    return matched / total if total else 0.0


@register_analyzer
class DelimitedListAnalyzer:
    """DSN001: text columns storing comma or semicolon separated lists."""

    rule_id = "DSN001"
    category = "design"
    severity: Severity = "medium"
    supported_engines: frozenset[Engine] = BOTH

    def run(self, context: ScanContext) -> list[FindingDraft]:
        min_ratio = context.float_config(self.rule_id, "min_pattern_ratio", 0.2)
        findings: list[FindingDraft] = []
        for table in context.snapshot.tables.values():
            for column in table.columns:
                if "char" not in column.data_type.lower() and "text" not in column.data_type.lower():
                    continue
                sample = context.samples.get((table.qualified_name, column.name))
                ratio = _ratio(sample.pattern_counts.get("delimited", 0), sample.sampled_rows) if sample else 0.0
                name_hint = any(part in column.name.lower() for part in _LIST_NAMES)
                if ratio < min_ratio and not name_hint:
                    continue
                findings.append(
                    draft(
                        context,
                        self.rule_id,
                        self.category,
                        self.severity,
                        f"{table.qualified_name}.{column.name}",
                        f"Lista delimitada en {column.name}",
                        "La columna parece almacenar varios valores separados por comas o punto y coma, "
                        "lo que impide consultar, indexar y validar cada valor por separado.",
                        "Normalizar los valores repetidos en una tabla hija o documentar un contrato "
                        "explícito de acceso mediante JSON.",
                        evidence={
                            "pattern": "delimited",
                            "match_ratio": round(ratio, 3),
                            "name_hint": name_hint,
                        },
                        suggested_sql=(
                            f"-- Plantilla orientativa; no se ejecuta.\n"
                            f"CREATE TABLE {table.name}_{column.name} ("
                            f"id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, value text);"
                        ),
                    )
                )
        return findings


@register_analyzer
class NumberedColumnGroupAnalyzer:
    """DSN002: parallel column groups such as phone1 and phone2."""

    rule_id = "DSN002"
    category = "design"
    severity: Severity = "medium"
    supported_engines: frozenset[Engine] = BOTH

    def run(self, context: ScanContext) -> list[FindingDraft]:
        findings: list[FindingDraft] = []
        for table in context.snapshot.tables.values():
            groups: dict[str, list[str]] = defaultdict(list)
            for column in table.columns:
                match = _NUMBERED.match(column.name)
                if match and match.group(1):
                    groups[match.group(1)].append(column.name)
            for base, columns in groups.items():
                if len(columns) < 2:
                    continue
                findings.append(
                    draft(
                        context,
                        self.rule_id,
                        self.category,
                        self.severity,
                        table.qualified_name,
                        f"Grupo de columnas numeradas: {base}",
                        f"Se detectaron {len(columns)} columnas paralelas ({', '.join(sorted(columns))}). "
                        "Ese patrón limita la cardinalidad y complica las consultas.",
                        "Reemplazar el grupo por una tabla hija con una columna de ordinal o tipo.",
                        evidence={"group": base, "columns": sorted(columns)},
                        suggested_sql=(
                            f"-- Plantilla de backfill; no se ejecuta.\n"
                            f"INSERT INTO {table.name}_{base} (owner_id, ordinal, value) "
                            f"SELECT id, 1, {sorted(columns)[0]} FROM {table.qualified_name};"
                        ),
                    )
                )
        return findings


@register_analyzer
class DateInTextAnalyzer:
    """DSN003: date or timestamp values stored in character columns."""

    rule_id = "DSN003"
    category = "design"
    severity: Severity = "high"
    supported_engines: frozenset[Engine] = BOTH

    def run(self, context: ScanContext) -> list[FindingDraft]:
        min_ratio = context.float_config(self.rule_id, "min_pattern_ratio", 0.5)
        findings: list[FindingDraft] = []
        for table in context.snapshot.tables.values():
            for column in table.columns:
                if "char" not in column.data_type.lower() and "text" not in column.data_type.lower():
                    continue
                sample = context.samples.get((table.qualified_name, column.name))
                ratio = _ratio(sample.pattern_counts.get("date", 0), sample.sampled_rows) if sample else 0.0
                name_hint = any(part in column.name.lower() for part in _DATE_NAMES)
                if ratio < min_ratio and not name_hint:
                    continue
                findings.append(
                    draft(
                        context,
                        self.rule_id,
                        self.category,
                        self.severity,
                        f"{table.qualified_name}.{column.name}",
                        f"Fecha almacenada como texto: {column.name}",
                        "Los valores con formato de fecha en una columna de texto impiden validar rangos, "
                        "ordenar cronológicamente y usar índices eficientes.",
                        "Migrar a DATE o TIMESTAMP con una política explícita de zona horaria.",
                        evidence={"pattern": "date", "match_ratio": round(ratio, 3)},
                        suggested_sql=(
                            f"-- Validar formatos antes de aplicar; no se ejecuta.\n"
                            f"ALTER TABLE {table.qualified_name} ALTER COLUMN {column.name} "
                            f"TYPE DATE USING {column.name}::date;"
                        ),
                    )
                )
        return findings


@register_analyzer
class MoneyInFloatAnalyzer:
    """DSN004: monetary values stored in approximate numeric types."""

    rule_id = "DSN004"
    category = "design"
    severity: Severity = "high"
    supported_engines: frozenset[Engine] = BOTH

    def run(self, context: ScanContext) -> list[FindingDraft]:
        findings: list[FindingDraft] = []
        for table in context.snapshot.tables.values():
            for column in table.columns:
                data_type = column.data_type.lower()
                if not any(part in data_type for part in ("float", "double", "real")):
                    continue
                if not any(part in column.name.lower() for part in _MONEY_NAMES):
                    continue
                findings.append(
                    draft(
                        context,
                        self.rule_id,
                        self.category,
                        self.severity,
                        f"{table.qualified_name}.{column.name}",
                        f"Importe con tipo aproximado: {column.name}",
                        "Los tipos de coma flotante introducen errores de redondeo en cálculos monetarios.",
                        "Usar NUMERIC o DECIMAL con escala fija y guardar la moneda en otra columna.",
                        evidence={"data_type": column.data_type},
                        suggested_sql=(
                            f"-- Revisar escala y redondeo; no se ejecuta.\n"
                            f"ALTER TABLE {table.qualified_name} ALTER COLUMN {column.name} "
                            f"TYPE NUMERIC(18,2) USING {column.name}::numeric(18,2);"
                        ),
                    )
                )
        return findings


@register_analyzer
class AlwaysPopulatedNullableAnalyzer:
    """DSN005: nullable columns fully populated across a large sample."""

    rule_id = "DSN005"
    category = "design"
    severity: Severity = "low"
    supported_engines: frozenset[Engine] = BOTH

    def run(self, context: ScanContext) -> list[FindingDraft]:
        min_rows = context.int_config(self.rule_id, "min_sampled_rows", 50)
        findings: list[FindingDraft] = []
        for (object_ref, column_name), sample in context.samples.items():
            if sample.sampled_rows < min_rows or sample.null_count:
                continue
            table = context.snapshot.tables.get(object_ref)
            column = next((item for item in table.columns if item.name == column_name), None) if table else None
            if column is None or not column.nullable:
                continue
            findings.append(
                draft(
                    context,
                    self.rule_id,
                    self.category,
                    self.severity,
                    f"{object_ref}.{column_name}",
                    f"Columna anulable siempre completada: {column_name}",
                    f"La columna admite nulos pero no aparece ninguno en {sample.sampled_rows} filas muestreadas.",
                    "Considerar NOT NULL después de verificar el contrato de carga, o documentar "
                    "la opcionalidad intencional.",
                    evidence={"sampled_rows": sample.sampled_rows, "null_count": sample.null_count},
                    suggested_sql=(
                        f"-- Verificar ingestas antes de aplicar; no se ejecuta.\n"
                        f"ALTER TABLE {object_ref} ALTER COLUMN {column_name} SET NOT NULL;"
                    ),
                )
            )
        return findings


@register_analyzer
class MixedNamingConventionAnalyzer:
    """DSN006: mixed identifier naming conventions."""

    rule_id = "DSN006"
    category = "design"
    severity: Severity = "low"
    supported_engines: frozenset[Engine] = BOTH

    def run(self, context: ScanContext) -> list[FindingDraft]:
        identifiers = [
            name
            for table in context.snapshot.tables.values()
            for name in (table.name, *(column.name for column in table.columns))
        ]
        snake = [name for name in identifiers if _SNAKE.match(name)]
        camel = [name for name in identifiers if _CAMEL.match(name)]
        if not snake or not camel:
            return []
        return [
            draft(
                context,
                self.rule_id,
                self.category,
                self.severity,
                context.snapshot.database,
                "Convenciones de nombres mezcladas",
                "El esquema combina identificadores snake_case y camelCase, lo que dificulta "
                "las convenciones de acceso y la generación de código.",
                "Adoptar una sola convención y renombrar gradualmente mediante vistas de compatibilidad.",
                evidence={"snake_case_examples": snake[:5], "camel_case_examples": camel[:5]},
                suggested_sql=None,
            )
        ]


@register_analyzer
class IsolatedTableAnalyzer:
    """DSN007: tables without primary or foreign key relationships."""

    rule_id = "DSN007"
    category = "design"
    severity: Severity = "medium"
    supported_engines: frozenset[Engine] = BOTH

    def run(self, context: ScanContext) -> list[FindingDraft]:
        tables = list(context.snapshot.tables.values())
        if len(tables) < 2:
            return []
        findings: list[FindingDraft] = []
        for table in tables:
            has_pk = any(column.is_primary_key for column in table.columns)
            has_fk = bool(table.foreign_keys)
            referenced = any(
                any(fk.ref_table.split(".")[-1] == table.name for fk in other.foreign_keys)
                for other in tables
                if other is not table
            )
            if has_pk or has_fk or referenced:
                continue
            findings.append(
                draft(
                    context,
                    self.rule_id,
                    self.category,
                    self.severity,
                    table.qualified_name,
                    f"Tabla aislada: {table.name}",
                    "La tabla no participa como clave primaria ni como extremo de una relación, "
                    "por lo que puede ser una tabla independiente o un modelo incompleto.",
                    "Confirmar si es un catálogo independiente; en caso contrario agregar las "
                    "relaciones que correspondan al modelo de dominio.",
                    evidence={"estimated_rows": table.estimated_rows},
                    suggested_sql=(
                        f"-- Validar limpieza de datos antes de aplicar; no se ejecuta.\n"
                        f"ALTER TABLE {table.qualified_name} ADD CONSTRAINT fk_{table.name}_parent "
                        f"FOREIGN KEY (<columna>) REFERENCES <tabla_padre> (<columna>);"
                    ),
                )
            )
        return findings


@register_analyzer
class WideTableAnalyzer:
    """DSN008: wide tables with many mostly nullable columns."""

    rule_id = "DSN008"
    category = "design"
    severity: Severity = "medium"
    supported_engines: frozenset[Engine] = BOTH

    def run(self, context: ScanContext) -> list[FindingDraft]:
        min_columns = context.int_config(self.rule_id, "min_columns", 20)
        findings: list[FindingDraft] = []
        for table in context.snapshot.tables.values():
            if len(table.columns) < min_columns:
                continue
            nullable = sum(1 for column in table.columns if column.nullable)
            if nullable / len(table.columns) < 0.5:
                continue
            findings.append(
                draft(
                    context,
                    self.rule_id,
                    self.category,
                    self.severity,
                    table.qualified_name,
                    f"Tabla ancha con columnas opcionales: {table.name}",
                    f"La tabla tiene {len(table.columns)} columnas y {nullable} admiten nulos, "
                    "lo que sugiere atributos opcionales agrupados en una sola entidad.",
                    "Separar una tabla núcleo con los atributos obligatorios y tablas verticales para los opcionales.",
                    evidence={"column_count": len(table.columns), "nullable_columns": nullable},
                    suggested_sql=None,
                )
            )
        return findings


@register_analyzer
class MissingAuditTimestampsAnalyzer:
    """DSN009: mutable business tables without audit timestamps."""

    rule_id = "DSN009"
    category = "design"
    severity: Severity = "low"
    supported_engines: frozenset[Engine] = BOTH

    def run(self, context: ScanContext) -> list[FindingDraft]:
        min_rows = context.int_config(self.rule_id, "min_rows", 1000)
        findings: list[FindingDraft] = []
        for table in context.snapshot.tables.values():
            if table.estimated_rows < min_rows:
                continue
            names = {column.name.lower() for column in table.columns}
            if names & set(_AUDIT_NAMES):
                continue
            findings.append(
                draft(
                    context,
                    self.rule_id,
                    self.category,
                    self.severity,
                    table.qualified_name,
                    f"Sin marcas de auditoría: {table.name}",
                    "La tabla contiene datos mutables y no expone columnas de creación o "
                    "actualización que permitan reconstruir su historial reciente.",
                    "Agregar marcas de tiempo con valores por defecto y un mecanismo controlado de actualización.",
                    evidence={"columns": [column.name for column in table.columns]},
                    suggested_sql=(
                        f"-- Revisar política de valores por defecto; no se ejecuta.\n"
                        f"ALTER TABLE {table.qualified_name} ADD COLUMN created_at "
                        f"timestamptz NOT NULL DEFAULT now();"
                    ),
                )
            )
        return findings
