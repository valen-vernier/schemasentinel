"""Tests for declarative quality rules, validators and PII analyzers."""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.analyzers.base import MetricSnapshot, QualityRuleSpec, RuleSettings, ScanContext
from app.connectors.base import SampleConfig, SampleStats, SchemaSnapshotData
from app.core.errors import AppError
from app.quality.models import load_rules_yaml
from app.quality.validators import build_quality_metrics, validate_rule
from app.services.sampling import summarize_sample

_YAML = """
rules:
  - name: Nulos de email
    object_ref: public.customers
    rule_kind: null_ratio
    column: email
    max_null_ratio: 0.1
  - name: Clave duplicada
    object_ref: public.customers
    rule_kind: duplicates
    columns: [external_id]
  - name: Formato de correo
    object_ref: public.customers
    rule_kind: format
    column: email
    expected: email
    max_invalid_ratio: 0.05
"""

_SAMPLE = SampleStats(
    table="public.customers",
    column="email",
    sampled_rows=100,
    null_count=15,
    distinct_count=80,
    masked_counts={"j***@e***": 90},
    pattern_counts={"email": 90},
)


def _context() -> ScanContext:
    return ScanContext(
        engine="postgres",
        snapshot=SchemaSnapshotData(engine="postgres", database="demo"),
        quality_metrics={
            name: MetricSnapshot(
                object_ref="public.customers",
                total_rows=100,
                null_count=15,
                distinct_count=80,
                duplicate_groups=6,
                invalid_count=10,
                sample=_SAMPLE,
            )
            for name in ("Nulos", "Duplicados", "Correo")
        },
    )


def test_yaml_loader_validates_rule_kinds() -> None:
    parsed = load_rules_yaml(_YAML)
    assert [rule.rule_kind for rule in parsed.rules] == ["null_ratio", "duplicates", "format"]
    with pytest.raises(AppError) as exc:
        load_rules_yaml("rules:\n  - name: Bad\n    object_ref: t\n    rule_kind: unknown\n")
    assert exc.value.code == "invalid_quality_rule"
    with pytest.raises(AppError):
        load_rules_yaml("rules:\n  - name: Bad\n    object_ref: t\n    rule_kind: range\n")


def test_quality_metrics_are_derived_from_samples() -> None:
    rules = (
        QualityRuleSpec("Formato", "public.customers", "format", {"column": "email", "expected": "email"}),
        QualityRuleSpec(
            "Cardinalidad", "public.settings", "cardinality", {"column": "setting_value", "max_distinct_ratio": 0.05}
        ),
    )
    email_sample = SampleStats(
        table="public.customers",
        column="email",
        sampled_rows=100,
        null_count=10,
        distinct_count=80,
        pattern_counts={"email": 80},
    )
    samples = {
        ("public.customers", "email"): email_sample,
        ("public.settings", "setting_value"): SampleStats(
            table="public.settings", column="setting_value", sampled_rows=100, distinct_count=1
        ),
    }
    metrics = build_quality_metrics(rules, samples, {})
    assert metrics["Formato"].invalid_count == 10
    assert metrics["Formato"].sample == email_sample
    assert metrics["Cardinalidad"].distinct_count == 1
    assert metrics["Cardinalidad"].total_rows == 100


def test_quality_metrics_derive_numeric_and_orphan_evidence() -> None:
    rules = (
        QualityRuleSpec("Rango", "public.orders", "range", {"column": "total", "minimum": 0, "maximum": 100}),
        QualityRuleSpec("Atipicos", "public.orders", "outliers", {"column": "total", "method": "iqr"}),
        QualityRuleSpec(
            "Orfanos",
            "public.items",
            "orphans",
            {
                "child_table": "public.items",
                "child_column": "order_id",
                "parent_table": "public.orders",
                "parent_column": "id",
            },
        ),
    )
    sample = summarize_sample(
        [{"value": value} for value in (10, 11, 12, 13, 14, 15, 250)],
        schema="public",
        table="orders",
        column="total",
        limit=100,
        config=SampleConfig(minimum=0, maximum=100),
    )
    metrics = build_quality_metrics(
        rules,
        {("public.orders", "total"): sample},
        {},
        {"public.items": {"orphan_count": 7}},
    )
    assert metrics["Rango"].invalid_count == 1
    assert metrics["Atipicos"].invalid_count == 1
    assert metrics["Orfanos"].orphan_count == 7


def test_validators_emit_masked_evidence_and_expected_ids() -> None:
    context = _context()
    rules = [
        QualityRuleSpec("Nulos", "public.customers", "null_ratio", {"column": "email", "max_null_ratio": 0.1}),
        QualityRuleSpec("Duplicados", "public.customers", "duplicates", {"columns": ["external_id"]}),
        QualityRuleSpec("Correo", "public.customers", "format", {"column": "email", "expected": "email"}),
    ]
    ids: set[str] = set()
    for rule in rules:
        for finding in validate_rule(context, rule, context.quality_metrics.get(rule.name)):
            ids.add(finding.rule_id)
            evidence = str(finding.evidence)
            assert "juan@example.com" not in evidence
    assert ids == {"DQ001", "DQ002", "DQ005"}


def test_severity_override_applies_to_configured_rule() -> None:
    context = _context()
    context.settings["DQ001"] = RuleSettings(severity_override="critical")
    rule = QualityRuleSpec("Nulos", "public.customers", "null_ratio", {"column": "email", "max_null_ratio": 0.1})
    findings = validate_rule(context, rule, context.quality_metrics[rule.name])
    assert findings and findings[0].severity == "critical"


def test_pii_analyzers_mask_all_evidence() -> None:
    from app.analyzers.base import get_analyzers

    context = _context()
    context.samples = {
        ("public.customers", "email"): SampleStats(
            table="public.customers",
            column="email",
            sampled_rows=4,
            masked_counts={"a***@e***": 4},
            pattern_counts={"email": 4},
        ),
        ("public.customers", "cuil"): SampleStats(
            table="public.customers",
            column="cuil",
            sampled_rows=4,
            masked_counts={"2***1": 4},
            pattern_counts={"cuit_valid": 4},
        ),
        ("public.customers", "card"): SampleStats(
            table="public.customers",
            column="card",
            sampled_rows=4,
            masked_counts={"4***1": 4},
            pattern_counts={"credit_card_luhn": 4},
        ),
    }
    context.settings["PII006"] = RuleSettings(config={"show_unmasked": True})
    ids: set[str] = set()
    findings: list[object] = []
    for analyzer in get_analyzers("postgres"):
        if not analyzer.rule_id.startswith("PII"):
            continue
        produced = analyzer.run(context)
        findings.extend(produced)
        ids.update(finding.rule_id for finding in produced)
    assert ids == {"PII001", "PII004", "PII005", "PII006"}
    for finding in findings:
        assert "4111111111111111" not in str(finding)
        assert "20000000001" not in str(finding)


def test_sampling_keeps_decimal_numeric_evidence_and_real_distinct_count() -> None:
    salary = summarize_sample(
        [{"value": Decimal(value)} for value in (10, 11, 12, 13, 14, 15, 16, 17, 18, 1000)],
        schema="public",
        table="employees",
        column="salary_amount",
        limit=100,
        config=SampleConfig(outlier_method="iqr", outlier_factor=1.5),
    )
    assert salary.outlier_count == 1
    assert salary.distinct_count == 10

    sku = summarize_sample(
        [{"value": f"SKU-{index:08d}"} for index in range(1, 101)],
        schema="public",
        table="products",
        column="sku",
        limit=100,
    )
    assert sku.distinct_count == 100
    assert len(sku.masked_counts) < 100
    assert "SKU-00000001" not in str(sku)
