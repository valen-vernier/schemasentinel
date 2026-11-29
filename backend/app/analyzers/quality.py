"""Configured data-quality analyzers (DQ001-DQ011)."""

from __future__ import annotations

from app.analyzers.base import Engine, FindingDraft, ScanContext, Severity, register_analyzer
from app.quality.validators import validate_rule

BOTH: frozenset[Engine] = frozenset({"postgres", "mysql"})


class _ConfiguredRuleAnalyzer:
    """Dispatch configured YAML rules of one kind to the shared validator."""

    rule_id: str = "DQ000"
    category: str = "data_quality"
    severity: Severity = "medium"
    supported_engines: frozenset[Engine] = BOTH
    rule_kind: str = ""

    def run(self, context: ScanContext) -> list[FindingDraft]:
        findings: list[FindingDraft] = []
        for rule in context.quality_rules:
            if rule.rule_kind != self.rule_kind or not rule.enabled:
                continue
            metrics = context.quality_metrics.get(rule.object_ref)
            findings.extend(validate_rule(context, rule, metrics))
        return findings


@register_analyzer
class NullRatioAnalyzer(_ConfiguredRuleAnalyzer):
    """DQ001: configured null-ratio thresholds."""

    rule_id = "DQ001"
    rule_kind = "null_ratio"


@register_analyzer
class DuplicateKeyAnalyzer(_ConfiguredRuleAnalyzer):
    """DQ002: configured duplicate-key checks."""

    rule_id = "DQ002"
    severity: Severity = "high"
    rule_kind = "duplicates"


@register_analyzer
class OrphanRowAnalyzer(_ConfiguredRuleAnalyzer):
    """DQ003: configured orphan-row checks."""

    rule_id = "DQ003"
    severity: Severity = "high"
    rule_kind = "orphans"


@register_analyzer
class RangeAnalyzer(_ConfiguredRuleAnalyzer):
    """DQ004: configured numeric or date bounds."""

    rule_id = "DQ004"
    severity: Severity = "high"
    rule_kind = "range"


@register_analyzer
class FormatAnalyzer(_ConfiguredRuleAnalyzer):
    """DQ005-DQ008: configured format checks."""

    rule_id = "DQ005"
    rule_kind = "format"


@register_analyzer
class OutlierAnalyzer(_ConfiguredRuleAnalyzer):
    """DQ009: configured statistical outlier checks."""

    rule_id = "DQ009"
    severity: Severity = "low"
    rule_kind = "outliers"


@register_analyzer
class CardinalityAnalyzer(_ConfiguredRuleAnalyzer):
    """DQ010-DQ011: configured distinct-ratio bounds."""

    rule_id = "DQ010"
    severity: Severity = "low"
    rule_kind = "cardinality"
