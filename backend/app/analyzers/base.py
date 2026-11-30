"""Analyzer protocol, finding drafts and plugin registry."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal, Protocol, cast

from app.connectors.base import ExplainResult, QueryStat, SampleStats, SchemaSnapshotData, TableStats

Severity = Literal["critical", "high", "medium", "low"]
Engine = Literal["postgres", "mysql"]
SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}


@dataclass(frozen=True)
class FindingDraft:
    """Rule output before it is attached to a scan and persisted."""

    rule_id: str
    category: str
    severity: Severity
    object_ref: str
    title: str
    description: str
    evidence: dict[str, object] = field(default_factory=dict)
    recommendation: str = ""
    suggested_sql: str | None = None

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-ready representation for API responses and reports."""
        return {
            "rule_id": self.rule_id,
            "category": self.category,
            "severity": self.severity,
            "object_ref": self.object_ref,
            "title": self.title,
            "description": self.description,
            "evidence": self.evidence,
            "recommendation": self.recommendation,
            "suggested_sql": self.suggested_sql,
        }


@dataclass(frozen=True)
class AnalyzerSkip:
    """One analyzer that was selected but could not run in this scan."""

    rule_id: str
    reason: str
    category: str = "performance"
    analyzer: str = ""


@dataclass(frozen=True)
class AnalysisResult:
    """Findings plus explicit analyzer skips for one snapshot."""

    findings: tuple[FindingDraft, ...]
    skipped: tuple[AnalyzerSkip, ...] = ()


@dataclass(frozen=True)
class MetricSnapshot:
    """Aggregate counters collected for one configured quality rule target."""

    object_ref: str
    total_rows: int = 0
    null_count: int = 0
    distinct_count: int = 0
    duplicate_groups: int = 0
    orphan_count: int = 0
    invalid_count: int = 0
    minimum: float | None = None
    maximum: float | None = None
    quantiles: dict[str, float] = field(default_factory=dict)
    sample: SampleStats | None = None


@dataclass(frozen=True)
class QualityRuleSpec:
    """Declarative quality rule loaded from YAML or database configuration."""

    name: str
    object_ref: str
    rule_kind: str
    config: dict[str, object]
    enabled: bool = True

    def rule_id_for_settings(self) -> str:
        """Return the catalog rule ID used for severity overrides."""
        mapping = {
            "null_ratio": "DQ001",
            "duplicates": "DQ002",
            "orphans": "DQ003",
            "range": "DQ004",
            "outliers": "DQ009",
        }
        if self.rule_kind == "format":
            expected = self.config.get("expected")
            formats = {"email": "DQ005", "cuil": "DQ006", "dni": "DQ007", "phone": "DQ008"}
            return formats.get(str(expected), "DQ005")
        if self.rule_kind == "cardinality":
            return "DQ010" if self.config.get("max_distinct_ratio") is not None else "DQ011"
        return mapping.get(self.rule_kind, self.rule_kind)


@dataclass(frozen=True)
class RuleSettings:
    """Per-organization configuration for one built-in rule."""

    enabled: bool = True
    severity_override: Severity | None = None
    config: dict[str, object] = field(default_factory=dict)


@dataclass
class ScanContext:
    """Immutable-enough inputs available to every analyzer in one scan."""

    engine: Engine
    snapshot: SchemaSnapshotData
    table_stats: dict[str, TableStats] = field(default_factory=dict)
    samples: dict[tuple[str, str], SampleStats] = field(default_factory=dict)
    index_usage: dict[tuple[str, str], int] = field(default_factory=dict)
    query_stats: tuple[QueryStat, ...] = ()
    query_stats_available: bool = True
    query_stats_reason: str = ""
    explain_plans: tuple[ExplainResult, ...] = ()
    quality_metrics: dict[str, MetricSnapshot] = field(default_factory=dict)
    quality_rules: tuple[QualityRuleSpec, ...] = ()
    settings: dict[str, RuleSettings] = field(default_factory=dict)

    def enabled(self, rule_id: str) -> bool:
        """Return whether a rule is enabled for this scan."""
        return self.settings.get(rule_id, RuleSettings()).enabled

    def config(self, rule_id: str, key: str, default: object) -> object:
        """Read one rule-specific configuration value."""
        return self.settings.get(rule_id, RuleSettings()).config.get(key, default)

    def int_config(self, rule_id: str, key: str, default: int) -> int:
        """Read an integer rule configuration value with a safe default."""
        value = self.config(rule_id, key, default)
        return value if isinstance(value, int) and not isinstance(value, bool) else default

    def float_config(self, rule_id: str, key: str, default: float) -> float:
        """Read a floating-point rule configuration value with a safe default."""
        value = self.config(rule_id, key, default)
        return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else default

    def severity(self, rule_id: str, default: Severity) -> Severity:
        """Resolve the effective severity including organization overrides."""
        override = self.settings.get(rule_id, RuleSettings()).severity_override
        return override or default


class Analyzer(Protocol):
    """Contract implemented by every rule plugin."""

    rule_id: str
    category: str
    severity: Severity
    supported_engines: frozenset[Engine]

    def run(self, context: ScanContext) -> list[FindingDraft]:
        """Return one draft per detected problem."""


_REGISTRY: dict[str, Analyzer] = {}
_BUILTINS_LOADED = False


def _load_builtins() -> None:
    """Import built-in rule modules so their decorators populate the registry."""
    global _BUILTINS_LOADED
    if _BUILTINS_LOADED:
        return
    from app.analyzers import design, indexes, maintenance, performance, pii, quality

    _ = (design, indexes, maintenance, performance, pii, quality)
    _BUILTINS_LOADED = True


def register_analyzer(analyzer: Analyzer | type[Analyzer]) -> Analyzer:
    """Register one analyzer class or instance in the global plugin registry."""
    instance = cast(Callable[[], Analyzer], analyzer)() if isinstance(analyzer, type) else analyzer
    if instance.rule_id in _REGISTRY:
        raise ValueError(f"duplicate analyzer rule_id: {instance.rule_id}")
    _REGISTRY[instance.rule_id] = instance
    return instance


def get_analyzers(engine: Engine, settings: dict[str, RuleSettings] | None = None) -> list[Analyzer]:
    """Return enabled analyzers that support ``engine``, ordered by rule ID."""
    _load_builtins()
    result: list[Analyzer] = []
    for rule_id in sorted(_REGISTRY):
        analyzer = _REGISTRY[rule_id]
        if engine not in analyzer.supported_engines:
            continue
        if settings is not None and not settings.get(rule_id, RuleSettings()).enabled:
            continue
        result.append(analyzer)
    return result


def draft(
    context: ScanContext,
    rule_id: str,
    category: str,
    default_severity: Severity,
    object_ref: str,
    title: str,
    description: str,
    recommendation: str,
    *,
    evidence: dict[str, object] | None = None,
    suggested_sql: str | None = None,
) -> FindingDraft:
    """Build a finding draft applying the configured severity override."""
    return FindingDraft(
        rule_id=rule_id,
        category=category,
        severity=context.severity(rule_id, default_severity),
        object_ref=object_ref,
        title=title,
        description=description,
        evidence=evidence or {},
        recommendation=recommendation,
        suggested_sql=suggested_sql,
    )
