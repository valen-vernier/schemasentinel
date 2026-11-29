"""Secure sampling: aggregate statistics and masked examples only."""

from __future__ import annotations

import re
from typing import Any

from app.connectors.base import SampleStats

_PATTERNS: dict[str, re.Pattern[str]] = {
    "email": re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$"),
    "cuil": re.compile(r"^\d{11}$"),
    "dni": re.compile(r"^\d{7,8}$"),
    "phone": re.compile(r"^(?:\+54)?[\s()\-]?\d{2,4}[\s()\-]?\d{6,8}$"),
    "credit_card": re.compile(r"^\d{13,19}$"),
    "delimited": re.compile(r"^[^,;]+(?:[,;][^,;]+)+$"),
    "date": re.compile(r"^\d{4}-\d{2}-\d{2}(?:[ T]\d{2}:\d{2}:\d{2}(?:\.\d+)?)?$"),
}
_CUIT_WEIGHTS = (5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3)


def luhn_ok(value: str) -> bool:
    """Return whether a digit string passes the Luhn checksum."""
    if not value.isdigit() or not 13 <= len(value) <= 19:
        return False
    total = 0
    for position, digit in enumerate(reversed(value)):
        number = int(digit)
        if position % 2 == 1:
            number *= 2
            if number > 9:
                number -= 9
        total += number
    return total % 10 == 0


def cuit_ok(value: str) -> bool:
    """Return whether an 11-digit CUIT/CUIL has a valid check digit."""
    if len(value) != 11 or not value.isdigit():
        return False
    total = sum(int(digit) * weight for digit, weight in zip(value[:10], _CUIT_WEIGHTS[:10], strict=True))
    check = 11 - total % 11
    if check == 11:
        check = 0
    elif check == 10:
        check = 9
    return check == int(value[-1])


def mask_value(value: object) -> str:
    """Mask a sampled value so it can never be persisted or displayed in raw form."""
    if value is None:
        return "<null>"
    text = str(value)
    if "@" in text:
        local, _, domain = text.partition("@")
        return f"{local[:1]}***@{domain[:1]}***"
    if len(text) > 4:
        return f"{text[:1]}***{text[-1:]}"
    return "***"


def classify_pattern(value: object) -> str | None:
    """Return the name of the first matching privacy pattern, if any."""
    if value is None:
        return None
    text = str(value).strip()
    if cuit_ok(text):
        return "cuit_valid"
    if luhn_ok(text):
        return "credit_card_luhn"
    for name, pattern in _PATTERNS.items():
        if pattern.fullmatch(text):
            return name
    return None


def summarize_sample(rows: list[dict[str, Any]], *, schema: str, table: str, column: str, limit: int) -> SampleStats:
    """Convert sampled rows into a :class:`SampleStats` with masked values only."""
    masked_counts: dict[str, int] = {}
    pattern_counts: dict[str, int] = {}
    null_count = 0
    distinct: set[str] = set()
    for row in rows:
        value = row.get("value")
        if value is None:
            null_count += 1
            continue
        masked = mask_value(value)
        masked_counts[masked] = masked_counts.get(masked, 0) + 1
        distinct.add(masked)
        pattern = classify_pattern(value)
        if pattern:
            pattern_counts[pattern] = pattern_counts.get(pattern, 0) + 1
    return SampleStats(
        table=f"{schema}.{table}",
        column=column,
        sampled_rows=min(len(rows), limit),
        null_count=null_count,
        distinct_count=len(distinct),
        masked_counts=dict(sorted(masked_counts.items(), key=lambda item: -item[1])[:20]),
        pattern_counts=pattern_counts,
    )
