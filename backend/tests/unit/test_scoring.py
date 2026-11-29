"""Tests for score aggregation."""

from __future__ import annotations

from app.analyzers.base import FindingDraft
from app.services.scoring import compute_score


def _finding(category: str, severity: str) -> FindingDraft:
    return FindingDraft(
        rule_id="TEST001",
        category=category,
        severity=severity,  # type: ignore[arg-type]
        object_ref="public.orders",
        title="t",
        description="d",
    )


def test_score_is_zero_when_there_are_no_findings() -> None:
    result = compute_score([])
    assert result.score == 100.0
    assert result.categories == ()


def test_score_groups_penalties_by_category() -> None:
    result = compute_score(
        [
            _finding("design", "high"),
            _finding("design", "medium"),
            _finding("quality", "low"),
        ]
    )
    assert result.score == 82.0
    assert [item.category for item in result.categories] == ["design", "quality"]
    assert result.categories[0].penalty == 17.0
    assert result.categories[1].score == 99.0
