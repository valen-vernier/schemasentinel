"""Tests for score aggregation."""

from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st

from app.analyzers.base import FindingDraft, Severity
from app.services.scoring import CATEGORY_CAPS, compute_score

_CATEGORIES = st.sampled_from(tuple(sorted(CATEGORY_CAPS)))
_RULE_IDS = st.sampled_from(("R1", "R2", "R3", "R4"))
_SEVERITIES = st.sampled_from(("critical", "high", "medium", "low"))


def _finding(category: str, severity: Severity, rule_id: str = "TEST001") -> FindingDraft:
    return FindingDraft(
        rule_id=rule_id,
        category=category,
        severity=severity,
        object_ref="public.orders",
        title="t",
        description="d",
    )


def _many(category: str, severity: Severity, rule_id: str, count: int) -> list[FindingDraft]:
    return [_finding(category, severity, rule_id) for _ in range(count)]


def test_category_caps_sum_to_one_hundred() -> None:
    assert sum(CATEGORY_CAPS.values()) == 100.0


def test_clean_snapshot_scores_at_least_ninety() -> None:
    result = compute_score([])
    assert result.score >= 90.0
    assert result.score == 100.0
    assert len(result.categories) == len(CATEGORY_CAPS)
    assert all(item.penalty == 0.0 for item in result.categories)


def test_score_groups_penalties_by_category() -> None:
    result = compute_score(
        [
            _finding("design", "high", "DSN001"),
            _finding("design", "medium", "DSN002"),
            _finding("data_quality", "low", "DQ001"),
        ]
    )
    by_category = {item.category: item for item in result.categories}
    assert by_category["design"].penalty == 4.0
    assert by_category["data_quality"].penalty == 0.6
    assert round(sum(item.score for item in result.categories), 2) == result.score
    assert 85.0 <= result.score <= 100.0


def test_repeated_rule_has_diminishing_returns() -> None:
    repeated = compute_score(_many("design", "high", "DSN001", 10)).score
    distinct = compute_score([_finding("design", "high", f"DSN{index:03d}") for index in range(10)]).score
    assert repeated > distinct
    assert repeated >= 85.0


def test_heavily_problematic_snapshot_lands_in_target_band() -> None:
    findings = [
        *_many("design", "medium", "DSN001", 27),
        *_many("design", "high", "DSN002", 7),
        *_many("design", "low", "DSN003", 4),
        *_many("indexes", "high", "IDX001", 17),
        *_many("indexes", "medium", "IDX002", 3),
        *_many("maintenance", "high", "MNT001", 16),
        *_many("pii", "high", "PII001", 8),
        *_many("pii", "medium", "PII002", 4),
        *_many("performance", "high", "PERF001", 1),
        *_many("performance", "medium", "PERF002", 1),
        *_many("data_quality", "medium", "DQ005", 1),
        *_many("data_quality", "low", "DQ010", 1),
        *_many("data_quality", "high", "DQ002", 5),
        *_many("data_quality", "high", "DQ003", 5),
    ]
    result = compute_score(findings)
    assert 30.0 <= result.score <= 50.0
    assert round(sum(item.score for item in result.categories), 2) == result.score


@given(
    base=st.lists(st.builds(_finding, category=_CATEGORIES, severity=_SEVERITIES, rule_id=_RULE_IDS), max_size=30),
    extra=st.builds(_finding, category=_CATEGORIES, severity=_SEVERITIES, rule_id=_RULE_IDS),
)
@settings(max_examples=150, deadline=None)
def test_score_stays_bounded_and_monotonic_when_findings_are_added(
    base: list[FindingDraft], extra: FindingDraft
) -> None:
    before = compute_score(base)
    after = compute_score([*base, extra])
    assert 0.0 <= before.score <= 100.0
    assert 0.0 <= after.score <= 100.0
    assert after.score <= before.score
