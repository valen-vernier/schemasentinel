"""Declarative data-quality rule models and YAML loader."""

from __future__ import annotations

from typing import Annotated, Literal

import yaml
from pydantic import BaseModel, Field, model_validator

from app.core.errors import AppError


class RuleBase(BaseModel):
    """Fields shared by every declarative quality rule."""

    name: str = Field(min_length=2, max_length=200)
    object_ref: str = Field(min_length=2, max_length=500)
    enabled: bool = True


class NullRatioRule(RuleBase):
    """Null-ratio threshold for one column."""

    rule_kind: Literal["null_ratio"] = "null_ratio"
    column: str
    max_null_ratio: float = Field(default=0.05, ge=0, le=1)
    sample_rows: int = Field(default=1000, gt=0)


class DuplicatesRule(RuleBase):
    """Duplicate-group threshold for a candidate key."""

    rule_kind: Literal["duplicates"] = "duplicates"
    columns: list[str] = Field(min_length=1)
    max_duplicate_groups: int = Field(default=0, ge=0)


class OrphansRule(RuleBase):
    """Orphan-row threshold for a relationship without an enforced FK."""

    rule_kind: Literal["orphans"] = "orphans"
    child_table: str
    child_column: str
    parent_table: str
    parent_column: str
    max_orphans: int = Field(default=0, ge=0)


class RangeRule(RuleBase):
    """Allowed minimum and maximum for a numeric or date column."""

    rule_kind: Literal["range"] = "range"
    column: str
    minimum: float | None = None
    maximum: float | None = None
    max_violations: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def has_bound(self) -> RangeRule:
        """Require at least one bound."""
        if self.minimum is None and self.maximum is None:
            raise ValueError("minimum or maximum is required")
        return self


class FormatRule(RuleBase):
    """Format check for a text column."""

    rule_kind: Literal["format"] = "format"
    column: str
    expected: Literal["email", "cuil", "dni", "phone"]
    max_invalid_ratio: float = Field(default=0.05, ge=0, le=1)


class OutliersRule(RuleBase):
    """Statistical outlier threshold using IQR or z-score."""

    rule_kind: Literal["outliers"] = "outliers"
    column: str
    method: Literal["iqr", "zscore"] = "iqr"
    factor: float = Field(default=1.5, gt=0)
    max_outliers: int = Field(default=0, ge=0)


class CardinalityRule(RuleBase):
    """Distinct-value ratio bounds for a categorical column."""

    rule_kind: Literal["cardinality"] = "cardinality"
    column: str
    min_distinct_ratio: float | None = Field(default=None, ge=0, le=1)
    max_distinct_ratio: float | None = Field(default=None, ge=0, le=1)

    @model_validator(mode="after")
    def has_bound(self) -> CardinalityRule:
        """Require at least one ratio bound."""
        if self.min_distinct_ratio is None and self.max_distinct_ratio is None:
            raise ValueError("min_distinct_ratio or max_distinct_ratio is required")
        return self


QualityRule = Annotated[
    NullRatioRule | DuplicatesRule | OrphansRule | RangeRule | FormatRule | OutliersRule | CardinalityRule,
    Field(discriminator="rule_kind"),
]


class QualityRuleSet(BaseModel):
    """Top-level document accepted by the YAML import endpoint."""

    rules: list[QualityRule] = Field(min_length=1)


def load_rules_yaml(text: str) -> QualityRuleSet:
    """Parse and validate a declarative quality-rule YAML document."""
    try:
        payload = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise AppError(400, "invalid_yaml", f"Invalid YAML: {type(exc).__name__}") from exc
    if not isinstance(payload, dict):
        raise AppError(400, "invalid_yaml", "YAML document must be an object with a rules list.")
    try:
        return QualityRuleSet.model_validate(payload)
    except ValueError as exc:
        raise AppError(422, "invalid_quality_rule", str(exc)) from exc
