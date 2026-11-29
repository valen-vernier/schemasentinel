"""Safe SQL identifier quoting for connector queries."""

from __future__ import annotations

import re

from app.core.errors import AppError

_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_$]*$")


def quote_identifier(value: str) -> str:
    """Validate and quote a MySQL identifier with backticks."""
    if not _IDENTIFIER.fullmatch(value):
        raise AppError(400, "invalid_identifier", "Invalid SQL identifier.")
    return f"`{value}`"
