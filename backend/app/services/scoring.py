"""Deterministic score computation for completed scans."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from app.analyzers.base import FindingDraft, Severity

SEVERITY_PENALTY: dict[Severity, float] = {
    "critical": 25.0,
    "high": 12.0,
    "medium": 5.0,
    "low": 1.0,
}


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


def compute_score(findings: Sequence[FindingDraft]) -> ScoreResult:
    """Aggregate finding penalties into a 0-100 score and category breakdown."""
    penalties: dict[str, float] = {}
    for finding in findings:
        penalties[finding.category] = penalties.get(finding.category, 0.0) + SEVERITY_PENALTY[finding.severity]
    categories = tuple(
        CategoryScore(category=category, penalty=round(penalty, 2), score=round(max(0.0, 100.0 - penalty), 2))
        for category, penalty in sorted(penalties.items())
    )
    total = sum(categories_penalty for categories_penalty in penalties.values())
    return ScoreResult(score=round(max(0.0, 100.0 - total), 2), categories=categories)
