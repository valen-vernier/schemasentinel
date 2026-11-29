"""Parametrized positive and negative coverage for every cataloged rule ID."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import pytest

from app.analyzers.base import (
    FindingDraft,
    MetricSnapshot,
    QualityRuleSpec,
    RuleSettings,
    ScanContext,
    get_analyzers,
)
from app.connectors.base import (
    ColumnInfo,
    ExplainResult,
    ForeignKeyInfo,
    IndexInfo,
    QueryStat,
    SampleStats,
    SchemaSnapshotData,
    TableInfo,
    TableStats,
)
from app.quality.validators import validate_rule

CATALOG_IDS = frozenset(
    {f"IDX{index:03d}" for index in range(1, 6)}
    | {f"DSN{index:03d}" for index in range(1, 10)}
    | {f"DQ{index:03d}" for index in range(1, 12)}
    | {f"PII{index:03d}" for index in range(1, 7)}
    | {f"PERF{index:03d}" for index in range(1, 6)}
    | {f"MNT{index:03d}" for index in range(1, 5)}
)


def _column(
    name: str,
    data_type: str = "text",
    nullable: bool = True,
    primary_key: bool = False,
) -> ColumnInfo:
    """Build one column descriptor for a scenario table."""
    return ColumnInfo(name, data_type, nullable, primary_key)


def _table(
    name: str,
    *,
    schema: str = "public",
    columns: tuple[ColumnInfo, ...] = (),
    indexes: tuple[IndexInfo, ...] = (),
    foreign_keys: tuple[ForeignKeyInfo, ...] = (),
    estimated_rows: int = 0,
) -> TableInfo:
    """Build one table descriptor with only the metadata a rule needs."""
    return TableInfo(
        schema=schema,
        name=name,
        columns=columns,
        indexes=indexes,
        foreign_keys=foreign_keys,
        estimated_rows=estimated_rows,
    )


def _tables(*tables: TableInfo) -> dict[str, TableInfo]:
    """Index table descriptors by their qualified names."""
    return {table.qualified_name: table for table in tables}


def _index(name: str, table: str, *columns: str, unique: bool = False) -> IndexInfo:
    """Build one index descriptor for a public-schema table."""
    return IndexInfo(name, f"public.{table}", columns, unique)


def _fk(
    name: str,
    table: str,
    column: str,
    ref_table: str = "public.customers",
    ref_column: str = "id",
) -> ForeignKeyInfo:
    """Build one foreign-key descriptor for a public-schema table."""
    return ForeignKeyInfo(name, f"public.{table}", (column,), ref_table, (ref_column,))


def _sample(
    column: str,
    *,
    table: str = "public.customers",
    sampled_rows: int = 100,
    null_count: int = 0,
    pattern_counts: dict[str, int] | None = None,
) -> SampleStats:
    """Build aggregate-only sample statistics for one column."""
    return SampleStats(
        table=table,
        column=column,
        sampled_rows=sampled_rows,
        null_count=null_count,
        pattern_counts=pattern_counts or {},
    )


def _samples(*samples: SampleStats) -> dict[tuple[str, str], SampleStats]:
    """Index sample statistics by table and column."""
    return {(sample.table, sample.column): sample for sample in samples}


def _table_stats(
    *,
    schema: str = "public",
    table: str = "orders",
    row_count: int = 0,
    dead_tuples: int = 0,
    seq_scan: int = 0,
    idx_scan: int = 0,
    size_bytes: int = 0,
    last_vacuum: str | None = None,
    last_analyze: str | None = None,
) -> TableStats:
    """Build runtime table statistics for one table."""
    return TableStats(
        schema=schema,
        table=table,
        row_count=row_count,
        dead_tuples=dead_tuples,
        seq_scan=seq_scan,
        idx_scan=idx_scan,
        size_bytes=size_bytes,
        last_vacuum=last_vacuum,
        last_analyze=last_analyze,
    )


def _stats(*items: TableStats) -> dict[str, TableStats]:
    """Index table statistics by qualified name."""
    return {f"{item.schema}.{item.table}": item for item in items}


def _context(
    *,
    tables: dict[str, TableInfo] | None = None,
    samples: dict[tuple[str, str], SampleStats] | None = None,
    table_stats: dict[str, TableStats] | None = None,
    index_usage: dict[tuple[str, str], int] | None = None,
    query_stats: tuple[QueryStat, ...] = (),
    explain_plans: tuple[ExplainResult, ...] = (),
    quality_rules: tuple[QualityRuleSpec, ...] = (),
    quality_metrics: dict[str, MetricSnapshot] | None = None,
    settings: dict[str, RuleSettings] | None = None,
) -> ScanContext:
    """Build a scan context with explicit inputs and defect-free defaults."""
    return ScanContext(
        engine="postgres",
        snapshot=SchemaSnapshotData(engine="postgres", database="demo", tables=tables or {}),
        table_stats=table_stats or {},
        samples=samples or {},
        index_usage=index_usage or {},
        query_stats=query_stats,
        explain_plans=explain_plans,
        quality_metrics=quality_metrics or {},
        quality_rules=quality_rules,
        settings=settings or {},
    )


@dataclass(frozen=True)
class Scenario:
    """Inputs and execution mode for one rule test case."""

    context: ScanContext
    rule: QualityRuleSpec | None = None
    metrics: MetricSnapshot | None = None
    validator: bool = False

    def findings(self, rule_id: str) -> list[FindingDraft]:
        """Run the scenario through the rule's registered analyzer or validator."""
        if self.validator:
            if self.rule is None:
                raise ValueError("validator scenarios require a quality rule")
            return validate_rule(self.context, self.rule, self.metrics)
        return [
            finding
            for analyzer in get_analyzers(self.context.engine)
            if analyzer.rule_id == rule_id
            for finding in analyzer.run(self.context)
        ]


def _assert_emitted(findings: list[FindingDraft], rule_id: str) -> None:
    """Assert that the exact rule ID is present among the findings."""
    assert rule_id in {finding.rule_id for finding in findings}


def _assert_absent(findings: list[FindingDraft], rule_id: str) -> None:
    """Assert that the exact rule ID is absent from the findings."""
    assert rule_id not in {finding.rule_id for finding in findings}


@dataclass(frozen=True)
class RuleMatrixEntry:
    """One rule's setups, assertions and demo-database trigger."""

    rule_id: str
    positive_setup: Callable[[], Scenario]
    negative_setup: Callable[[], Scenario]
    positive_assertion: Callable[[list[FindingDraft], str], None]
    negative_assertion: Callable[[list[FindingDraft], str], None]
    demo_trigger: str


def _entry(
    rule_id: str,
    positive_setup: Callable[[], Scenario],
    negative_setup: Callable[[], Scenario],
    demo_trigger: str,
    *,
    positive_assertion: Callable[[list[FindingDraft], str], None] = _assert_emitted,
    negative_assertion: Callable[[list[FindingDraft], str], None] = _assert_absent,
) -> RuleMatrixEntry:
    """Create a matrix row with the standard exact-ID assertions by default."""
    return RuleMatrixEntry(
        rule_id=rule_id,
        positive_setup=positive_setup,
        negative_setup=negative_setup,
        positive_assertion=positive_assertion,
        negative_assertion=negative_assertion,
        demo_trigger=demo_trigger,
    )


def _quality_scenario(
    rule_kind: str,
    config: dict[str, object],
    metrics: MetricSnapshot,
    *,
    object_ref: str = "public.customers",
    validator: bool = False,
) -> Scenario:
    """Build a configured quality-rule scenario for analyzer or validator execution."""
    rule = QualityRuleSpec(
        name=rule_kind.replace("_", " ").title(),
        object_ref=object_ref,
        rule_kind=rule_kind,
        config=config,
    )
    context = _context(quality_rules=(rule,), quality_metrics={object_ref: metrics})
    return Scenario(context=context, rule=rule, metrics=metrics, validator=validator)


RULE_MATRIX: tuple[RuleMatrixEntry, ...] = (
    _entry(
        "IDX001",
        lambda: Scenario(
            _context(
                tables=_tables(_table("orders", foreign_keys=(_fk("fk_orders_customer", "orders", "customer_id"),)))
            )
        ),
        lambda: Scenario(
            _context(
                tables=_tables(
                    _table(
                        "orders",
                        columns=(_column("customer_id", "integer"),),
                        indexes=(_index("ix_orders_customer", "orders", "customer_id"),),
                        foreign_keys=(_fk("fk_orders_customer", "orders", "customer_id"),),
                    )
                )
            )
        ),
        "PostgreSQL order_items.order_id (fk_order_items_order) has no leading-column index.",
    ),
    _entry(
        "IDX002",
        lambda: Scenario(
            _context(
                tables=_tables(
                    _table(
                        "customers",
                        indexes=(
                            _index("idx_customers_email", "customers", "email"),
                            _index("idx_customers_email_created", "customers", "email", "created_at"),
                        ),
                    )
                )
            )
        ),
        lambda: Scenario(
            _context(
                tables=_tables(
                    _table(
                        "customers",
                        indexes=(
                            _index("idx_customers_email", "customers", "email"),
                            _index("idx_customers_created", "customers", "created_at"),
                        ),
                    )
                )
            )
        ),
        "customers(email) plus customers(email, created_at); also products(name) and orders(customer_id).",
    ),
    _entry(
        "IDX003",
        lambda: Scenario(
            _context(
                tables=_tables(_table("orders", indexes=(_index("ix_orders_status", "orders", "status"),))),
                index_usage={("public.orders", "ix_orders_status"): 0},
            )
        ),
        lambda: Scenario(
            _context(
                tables=_tables(_table("orders", indexes=(_index("ix_orders_status", "orders", "status"),))),
                index_usage={("public.orders", "ix_orders_status"): 20},
            )
        ),
        "Not demonstrated by demo seed - requires index_usage counters at or below max_scans for an existing "
        "index such as public.products.idx_products_name.",
    ),
    _entry(
        "IDX004",
        lambda: Scenario(
            _context(
                tables=_tables(_table("orders", estimated_rows=50_000)),
                table_stats=_stats(_table_stats(row_count=50_000, seq_scan=100, idx_scan=0)),
            )
        ),
        lambda: Scenario(
            _context(
                tables=_tables(_table("orders", estimated_rows=50_000)),
                table_stats=_stats(_table_stats(row_count=50_000, seq_scan=0, idx_scan=100)),
            )
        ),
        "Not demonstrated by demo seed - requires TableStats seq_scan/idx_scan activity on public.orders with "
        "seq_scan_ratio at least 0.8 and at least 10,000 rows.",
    ),
    _entry(
        "IDX005",
        lambda: Scenario(_context(tables=_tables(_table("audit_events", columns=(_column("actor"),))))),
        lambda: Scenario(
            _context(tables=_tables(_table("customers", columns=(_column("customer_id", "integer", False, True),))))
        ),
        "audit_events and legacy_notes_dump have no primary key.",
    ),
    _entry(
        "DSN001",
        lambda: Scenario(
            _context(
                tables=_tables(_table("customers", columns=(_column("tags"),))),
                samples=_samples(_sample("tags", pattern_counts={"delimited": 100})),
            )
        ),
        lambda: Scenario(
            _context(
                tables=_tables(_table("customers", columns=(_column("notes"),))),
                samples=_samples(_sample("notes")),
            )
        ),
        "products.tags stores CSV values such as electronics,featured.",
    ),
    _entry(
        "DSN002",
        lambda: Scenario(_context(tables=_tables(_table("customers", columns=(_column("phone1"), _column("phone2")))))),
        lambda: Scenario(_context(tables=_tables(_table("customers", columns=(_column("phone"), _column("fax")))))),
        "customers.phone1, phone2 and phone3 form a numbered group.",
    ),
    _entry(
        "DSN003",
        lambda: Scenario(
            _context(
                tables=_tables(_table("customers", columns=(_column("birth_date_text", "varchar(10)"),))),
                samples=_samples(_sample("birth_date_text", pattern_counts={"date": 100})),
            )
        ),
        lambda: Scenario(
            _context(
                tables=_tables(_table("customers", columns=(_column("notes", "varchar(10)"),))),
                samples=_samples(_sample("notes")),
            )
        ),
        "employees.hire_date_text, customers.birth_date_text, orders.order_date_text and "
        "legacy_notes_dump.imported_at store dates as text.",
    ),
    _entry(
        "DSN004",
        lambda: Scenario(
            _context(tables=_tables(_table("products", columns=(_column("cost_double", "double precision"),))))
        ),
        lambda: Scenario(
            _context(tables=_tables(_table("products", columns=(_column("cost_amount", "numeric(12,2)"),))))
        ),
        "products.cost_double, products.list_price_double and payments.amount_float use approximate types.",
    ),
    _entry(
        "DSN005",
        lambda: Scenario(
            _context(
                tables=_tables(_table("customers", columns=(_column("middle_name"),))),
                samples=_samples(_sample("middle_name", sampled_rows=60)),
            )
        ),
        lambda: Scenario(
            _context(
                tables=_tables(_table("customers", columns=(_column("middle_name"),))),
                samples=_samples(_sample("middle_name", sampled_rows=60, null_count=1)),
            )
        ),
        "customers.middle_name and products.short_description are nullable but always populated.",
    ),
    _entry(
        "DSN006",
        lambda: Scenario(
            _context(
                tables=_tables(
                    _table("usr_account", columns=(_column("loginName"),)),
                    _table("customer_account", columns=(_column("account_id", "integer", False, True),)),
                )
            )
        ),
        lambda: Scenario(
            _context(
                tables=_tables(_table("customer_account", columns=(_column("account_id", "integer", False, True),)))
            )
        ),
        "Not demonstrated by demo seed - requires camelCase identifiers starting with a lowercase letter "
        '(e.g. loginName) alongside snake_case; "UsrAccount" is PascalCase and does not match the detector.',
    ),
    _entry(
        "DSN007",
        lambda: Scenario(
            _context(
                tables=_tables(
                    _table("customers", columns=(_column("customer_id", "integer", False, True),)),
                    _table("legacy_notes_dump", columns=(_column("note_text"),)),
                )
            )
        ),
        lambda: Scenario(
            _context(
                tables=_tables(
                    _table("customers", columns=(_column("customer_id", "integer", False, True),)),
                    _table("settings", columns=(_column("setting_key", "varchar(80)", False, True),)),
                )
            )
        ),
        "legacy_notes_dump has no key or relationships; audit_events is also isolated.",
    ),
    _entry(
        "DSN008",
        lambda: Scenario(
            _context(tables=_tables(_table("wide_events", columns=tuple(_column(f"attr_{n}") for n in range(20)))))
        ),
        lambda: Scenario(
            _context(
                tables=_tables(
                    _table("wide_events", columns=tuple(_column(f"attr_{n}", nullable=False) for n in range(20)))
                )
            )
        ),
        "Not demonstrated by demo seed - requires at least 20 columns with at least half nullable; products has "
        "38 columns but only 2 are nullable.",
    ),
    _entry(
        "DSN009",
        lambda: Scenario(
            _context(
                tables=_tables(
                    _table(
                        "inventory",
                        columns=(_column("inventory_id", "integer", False, True),),
                        estimated_rows=8_000,
                    )
                )
            )
        ),
        lambda: Scenario(
            _context(
                tables=_tables(
                    _table(
                        "inventory",
                        columns=(
                            _column("inventory_id", "integer", False, True),
                            _column("created_at", "timestamp", False),
                            _column("updated_at", "timestamp", False),
                        ),
                        estimated_rows=8_000,
                    )
                )
            )
        ),
        "inventory has 8000 rows and no audit timestamps; settings and legacy_notes_dump also lack them.",
    ),
    _entry(
        "DQ001",
        lambda: _quality_scenario(
            "null_ratio",
            {"column": "sale_price", "max_null_ratio": 0.05},
            MetricSnapshot(object_ref="public.products", total_rows=100, null_count=10),
            object_ref="public.products",
        ),
        lambda: _quality_scenario(
            "null_ratio",
            {"column": "sale_price", "max_null_ratio": 0.05},
            MetricSnapshot(object_ref="public.products", total_rows=100, null_count=5),
            object_ref="public.products",
        ),
        "products.sale_price is NULL every 17th row; requires a configured null_ratio rule below that ratio.",
    ),
    _entry(
        "DQ002",
        lambda: _quality_scenario(
            "duplicates",
            {"columns": ["email"]},
            MetricSnapshot(object_ref="public.customers", total_rows=100, duplicate_groups=3),
        ),
        lambda: _quality_scenario(
            "duplicates",
            {"columns": ["email"]},
            MetricSnapshot(object_ref="public.customers", total_rows=100, duplicate_groups=0),
        ),
        "customers.email repeats duplicate.customer@example.com; requires a configured duplicates rule.",
    ),
    _entry(
        "DQ003",
        lambda: _quality_scenario(
            "orphans",
            {
                "child_column": "warehouse_id",
                "parent_table": "public.warehouses",
                "parent_column": "warehouse_id",
            },
            MetricSnapshot(object_ref="public.inventory", total_rows=100, orphan_count=7),
            object_ref="public.inventory",
        ),
        lambda: _quality_scenario(
            "orphans",
            {
                "child_column": "warehouse_id",
                "parent_table": "public.warehouses",
                "parent_column": "warehouse_id",
            },
            MetricSnapshot(object_ref="public.inventory", total_rows=100, orphan_count=0),
            object_ref="public.inventory",
        ),
        "inventory.warehouse_id = 9999, shipments.order_id = 999999 and returns.order_id = 999999; "
        "requires a configured orphans rule.",
    ),
    _entry(
        "DQ004",
        lambda: _quality_scenario(
            "range",
            {"column": "age", "minimum": 0, "maximum": 120},
            MetricSnapshot(object_ref="public.customers", total_rows=100, invalid_count=5),
        ),
        lambda: _quality_scenario(
            "range",
            {"column": "age", "minimum": 0, "maximum": 120},
            MetricSnapshot(object_ref="public.customers", total_rows=100, invalid_count=0),
        ),
        "customers.age contains 250 and -4; requires a configured range rule.",
    ),
    _entry(
        "DQ005",
        lambda: _quality_scenario(
            "format",
            {"column": "email", "expected": "email"},
            MetricSnapshot(object_ref="public.customers", total_rows=100, invalid_count=20),
        ),
        lambda: _quality_scenario(
            "format",
            {"column": "email", "expected": "email"},
            MetricSnapshot(object_ref="public.customers", total_rows=100, invalid_count=0),
        ),
        "customers.email contains bad-email-* and not-an-email; requires a configured format rule with email.",
    ),
    _entry(
        "DQ006",
        lambda: _quality_scenario(
            "format",
            {"column": "cuit_text", "expected": "cuil"},
            MetricSnapshot(object_ref="public.customers", total_rows=100, invalid_count=20),
            object_ref="public.customers",
            validator=True,
        ),
        lambda: _quality_scenario(
            "format",
            {"column": "cuit_text", "expected": "cuil"},
            MetricSnapshot(object_ref="public.customers", total_rows=100, invalid_count=0),
            object_ref="public.customers",
            validator=True,
        ),
        "customers.cuit_text includes 20-12345678-1 (expected ...-6); requires a configured format rule with cuil.",
    ),
    _entry(
        "DQ007",
        lambda: _quality_scenario(
            "format",
            {"column": "dni_text", "expected": "dni"},
            MetricSnapshot(object_ref="public.customers", total_rows=100, invalid_count=20),
            object_ref="public.customers",
            validator=True,
        ),
        lambda: _quality_scenario(
            "format",
            {"column": "dni_text", "expected": "dni"},
            MetricSnapshot(object_ref="public.customers", total_rows=100, invalid_count=0),
            object_ref="public.customers",
            validator=True,
        ),
        "customers.dni_text contains DNI-<n> and 123; requires a configured format rule with dni.",
    ),
    _entry(
        "DQ008",
        lambda: _quality_scenario(
            "format",
            {"column": "phone3", "expected": "phone"},
            MetricSnapshot(object_ref="public.customers", total_rows=100, invalid_count=20),
            object_ref="public.customers",
            validator=True,
        ),
        lambda: _quality_scenario(
            "format",
            {"column": "phone3", "expected": "phone"},
            MetricSnapshot(object_ref="public.customers", total_rows=100, invalid_count=0),
            object_ref="public.customers",
            validator=True,
        ),
        "customers.phone3 has empty strings and invalid-phone; requires a configured format rule with phone.",
    ),
    _entry(
        "DQ009",
        lambda: _quality_scenario(
            "outliers",
            {"column": "salary_amount", "method": "iqr"},
            MetricSnapshot(object_ref="public.employees", total_rows=100, invalid_count=5),
            object_ref="public.employees",
        ),
        lambda: _quality_scenario(
            "outliers",
            {"column": "salary_amount", "method": "iqr"},
            MetricSnapshot(object_ref="public.employees", total_rows=100, invalid_count=0),
            object_ref="public.employees",
        ),
        "employees.salary_amount has 99999999.99 outliers; requires a configured outliers rule.",
    ),
    _entry(
        "DQ010",
        lambda: _quality_scenario(
            "cardinality",
            {"column": "setting_value", "max_distinct_ratio": 0.05},
            MetricSnapshot(object_ref="public.settings", total_rows=100, distinct_count=1),
            object_ref="public.settings",
        ),
        lambda: _quality_scenario(
            "cardinality",
            {"column": "setting_value", "max_distinct_ratio": 0.05},
            MetricSnapshot(object_ref="public.settings", total_rows=100, distinct_count=50),
            object_ref="public.settings",
        ),
        "settings.setting_value is constantly enabled; requires a configured cardinality rule with max_distinct_ratio.",
    ),
    _entry(
        "DQ011",
        lambda: _quality_scenario(
            "cardinality",
            {"column": "sku", "min_distinct_ratio": 0.99},
            MetricSnapshot(object_ref="public.products", total_rows=100, distinct_count=100),
            object_ref="public.products",
            validator=True,
        ),
        lambda: _quality_scenario(
            "cardinality",
            {"column": "sku", "min_distinct_ratio": 0.99},
            MetricSnapshot(object_ref="public.products", total_rows=100, distinct_count=10),
            object_ref="public.products",
            validator=True,
        ),
        "products.sku is unique/high cardinality; requires a configured cardinality rule with min_distinct_ratio.",
    ),
    _entry(
        "PII001",
        lambda: Scenario(_context(samples=_samples(_sample("email", pattern_counts={"email": 100})))),
        lambda: Scenario(_context(samples=_samples(_sample("notes")))),
        "customers.email, employees.email and suppliers.contact_email contain email values.",
    ),
    _entry(
        "PII002",
        lambda: Scenario(_context(samples=_samples(_sample("phone1", pattern_counts={"phone": 100})))),
        lambda: Scenario(_context(samples=_samples(_sample("notes")))),
        "customers.phone1, phone2, phone3 and suppliers.phone_number contain phone values.",
    ),
    _entry(
        "PII003",
        lambda: Scenario(_context(samples=_samples(_sample("dni_text", pattern_counts={"dni": 100})))),
        lambda: Scenario(_context(samples=_samples(_sample("notes")))),
        "customers.dni_text and employees.dni_text contain DNI-shaped values.",
    ),
    _entry(
        "PII004",
        lambda: Scenario(_context(samples=_samples(_sample("cuit_text", pattern_counts={"cuit_valid": 100})))),
        lambda: Scenario(_context(samples=_samples(_sample("notes")))),
        "customers.cuit_text and suppliers.cuit_text match the CUIT name hint and contain CUIT-like values.",
    ),
    _entry(
        "PII005",
        lambda: Scenario(_context(samples=_samples(_sample("card_number", pattern_counts={"credit_card_luhn": 100})))),
        lambda: Scenario(_context(samples=_samples(_sample("notes")))),
        "Not demonstrated by demo seed - requires Luhn-valid 13-19 digit values in a card-like column such as "
        "card_number sampled as credit_card_luhn.",
    ),
    _entry(
        "PII006",
        lambda: Scenario(_context(settings={"PII006": RuleSettings(config={"show_unmasked": True})})),
        lambda: Scenario(_context()),
        "Not demonstrated by demo seed - requires the PII006 setting show_unmasked: true.",
    ),
    _entry(
        "PERF001",
        lambda: Scenario(
            _context(query_stats=(QueryStat("slow-fp", "SELECT 1", calls=10, mean_ms=350.0, total_ms=3500.0),))
        ),
        lambda: Scenario(
            _context(query_stats=(QueryStat("fast-fp", "SELECT 1", calls=10, mean_ms=10.0, total_ms=100.0),))
        ),
        "Not demonstrated by demo seed - requires engine digest rows (pg_stat_statements is optional) with mean_ms "
        "above PERF001.mean_ms.",
    ),
    _entry(
        "PERF002",
        lambda: Scenario(
            _context(
                query_stats=(
                    QueryStat("variant-fp", "SELECT 1 WHERE id = 1"),
                    QueryStat("variant-fp", "SELECT 1 WHERE id = 2"),
                ),
                settings={"PERF002": RuleSettings(config={"min_variants": 2})},
            )
        ),
        lambda: Scenario(
            _context(
                query_stats=(QueryStat("variant-fp", "SELECT 1 WHERE id = 1"),),
                settings={"PERF002": RuleSettings(config={"min_variants": 2})},
            )
        ),
        "Not demonstrated by demo seed - requires several normalized digest rows sharing one fingerprint above "
        "PERF002.min_variants.",
    ),
    _entry(
        "PERF003",
        lambda: Scenario(_context(explain_plans=(ExplainResult("Seq Scan on orders", ("Seq Scan",), 50_000),))),
        lambda: Scenario(_context(explain_plans=(ExplainResult("Index Scan on orders", ("Index Scan",), 50_000),))),
        "Not demonstrated by demo seed - requires an EXPLAIN plan with a Seq Scan node estimating at least "
        "10,000 rows.",
    ),
    _entry(
        "PERF004",
        lambda: Scenario(_context(explain_plans=(ExplainResult("Sort on orders", ("Sort",), 50_000),))),
        lambda: Scenario(_context(explain_plans=(ExplainResult("Index Scan on orders", ("Index Scan",), 50_000),))),
        "Not demonstrated by demo seed - requires an EXPLAIN plan with a Sort node estimating at least 10,000 rows.",
    ),
    _entry(
        "PERF005",
        lambda: Scenario(_context(explain_plans=(ExplainResult("Nested Loop over orders", ("Nested Loop",), 50_000),))),
        lambda: Scenario(_context(explain_plans=(ExplainResult("Index Scan on orders", ("Index Scan",), 50_000),))),
        "Not demonstrated by demo seed - requires an EXPLAIN plan with a Nested Loop node estimating at least "
        "10,000 rows.",
    ),
    _entry(
        "MNT001",
        lambda: Scenario(
            _context(
                tables=_tables(_table("orders")),
                table_stats=_stats(_table_stats(row_count=100_000, dead_tuples=60_000, size_bytes=50_000_000)),
            )
        ),
        lambda: Scenario(
            _context(
                tables=_tables(_table("orders")),
                table_stats=_stats(_table_stats(row_count=100_000, dead_tuples=0, size_bytes=50_000_000)),
            )
        ),
        "Not demonstrated by demo seed - requires TableStats with size_bytes >= 10,000,000 and a dead-row ratio "
        "above 0.2, for example on public.orders.",
    ),
    _entry(
        "MNT002",
        lambda: Scenario(
            _context(
                tables=_tables(_table("orders")),
                table_stats=_stats(_table_stats(row_count=100_000, dead_tuples=60_000)),
            )
        ),
        lambda: Scenario(
            _context(
                tables=_tables(_table("orders")),
                table_stats=_stats(_table_stats(row_count=100_000, dead_tuples=0)),
            )
        ),
        "Not demonstrated by demo seed - requires PostgreSQL n_dead_tup ratio above 0.15, for example on "
        "public.orders.",
    ),
    _entry(
        "MNT003",
        lambda: Scenario(
            _context(
                tables=_tables(_table("orders")),
                table_stats=_stats(_table_stats(row_count=200_000, last_vacuum=None)),
            )
        ),
        lambda: Scenario(
            _context(
                tables=_tables(_table("orders")),
                table_stats=_stats(_table_stats(row_count=200_000, last_vacuum="2026-01-01 00:00:00")),
            )
        ),
        "Not demonstrated by demo seed - requires a PostgreSQL table above 100,000 rows with last_vacuum and "
        "last_autovacuum unset, for example public.orders.",
    ),
    _entry(
        "MNT004",
        lambda: Scenario(
            _context(
                tables=_tables(_table("orders")),
                table_stats=_stats(_table_stats(row_count=200_000, size_bytes=50_000_000, last_analyze=None)),
            )
        ),
        lambda: Scenario(
            _context(
                tables=_tables(_table("orders")),
                table_stats=_stats(
                    _table_stats(row_count=200_000, size_bytes=50_000_000, last_analyze="2026-01-01 00:00:00")
                ),
            )
        ),
        "Not demonstrated by demo seed - requires last_analyze and last_autoanalyze absent on a large table such "
        "as public.orders; the PostgreSQL seed ends with ANALYZE.",
    ),
)


def test_matrix_covers_rules_catalog() -> None:
    """Check that the matrix lists every cataloged rule ID exactly once."""
    rule_ids = [entry.rule_id for entry in RULE_MATRIX]
    assert len(rule_ids) == len(CATALOG_IDS)
    assert set(rule_ids) == CATALOG_IDS
    assert all(entry.demo_trigger for entry in RULE_MATRIX)


@pytest.mark.parametrize(
    "entry",
    RULE_MATRIX,
    ids=[f"{item.rule_id}-positive" for item in RULE_MATRIX],
)
def test_rule_positive(entry: RuleMatrixEntry) -> None:
    """Assert that each rule's positive scenario emits its exact rule ID."""
    findings = entry.positive_setup().findings(entry.rule_id)
    entry.positive_assertion(findings, entry.rule_id)


@pytest.mark.parametrize(
    "entry",
    RULE_MATRIX,
    ids=[f"{item.rule_id}-negative" for item in RULE_MATRIX],
)
def test_rule_negative(entry: RuleMatrixEntry) -> None:
    """Assert that each rule's negative scenario omits its exact rule ID."""
    findings = entry.negative_setup().findings(entry.rule_id)
    entry.negative_assertion(findings, entry.rule_id)
