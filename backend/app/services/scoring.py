"""Deterministic score computation for completed scans.

Category caps sum to 100: design 20, indexes 20, data_quality 15, pii 15,
performance 15, maintenance 15. See ADR-0010 for the calibration rationale.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from app.analyzers.base import FindingDraft, Severity

CATEGORY_CAPS: dict[str, float] = {
    "design": 20.0,
    "indexes": 20.0,
    "data_quality": 15.0,
    "pii": 15.0,
    "performance": 15.0,
    "maintenance": 15.0,
}
SEVERITY_WEIGHTS: dict[Severity, float] = {
    "critical": 4.0,
    "high": 3.0,
    "medium": 2.0,
    "low": 1.0,
}
SEVERITY_RANK: dict[Severity, int] = {
    "critical": 3,
    "high": 2,
    "medium": 1,
    "low": 0,
}
SATURATION_POINTS = 20.0


@dataclass(frozen=True)
class CategoryScore:
    """Score contribution for one finding category."""

    category: str
    penalty: float
    score: float


@dataclass(frozen=True)
class ScoreResult:
    """Overall score plus per-category contributions."""

    score: float
    categories: tuple[CategoryScore, ...]


def _repetition_factor(count: int) -> float:
    """Return the decaying multiplier for repeated findings of one rule."""
    return 1.0 + 2.0 * (1.0 - 2.0 ** (-(count - 1)))


def _weighted_points(findings: Sequence[FindingDraft]) -> dict[str, float]:
    """Aggregate severity weights per category with diminishing returns per rule."""
    grouped: dict[tuple[str, str], list[Severity]] = {}
    for finding in findings:
        grouped.setdefault((finding.category, finding.rule_id), []).append(finding.severity)
    weighted: dict[str, float] = {}
    for (category, _), severities in grouped.items():
        severity = max(severities, key=lambda item: SEVERITY_RANK[item])
        points = SEVERITY_WEIGHTS[severity] * _repetition_factor(len(severities))
        weighted[category] = weighted.get(category, 0.0) + points
    return weighted


def compute_score(findings: Sequence[FindingDraft]) -> ScoreResult:
    """Aggregate findings into a capped 0-100 score and category breakdown."""
    weighted = _weighted_points(findings)
    all_categories = {category: weighted.get(category, 0.0) for category in CATEGORY_CAPS}
    all_categories.update({category: points for category, points in weighted.items() if category not in CATEGORY_CAPS})
    categories = tuple(
        CategoryScore(
            category=category,
            penalty=round(CATEGORY_CAPS.get(category, 0.0) * min(1.0, points / SATURATION_POINTS), 2),
            score=round(
                CATEGORY_CAPS.get(category, 0.0)
                - CATEGORY_CAPS.get(category, 0.0) * min(1.0, points / SATURATION_POINTS),
                2,
            ),
        )
        for category, points in sorted(all_categories.items())
    )
    return ScoreResult(score=round(sum(item.score for item in categories), 2), categories=categories)
