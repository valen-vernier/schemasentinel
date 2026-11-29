"""SQL validation and fingerprinting for performance analysis."""

from __future__ import annotations

import re

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError

from app.core.errors import AppError

MAX_QUERY_LENGTH = 10_000


def ensure_single_select(query: str) -> str:
    """Validate that *query* is one read-only SELECT before it reaches EXPLAIN."""
    if not query or len(query) > MAX_QUERY_LENGTH:
        raise AppError(400, "invalid_query", "Query is empty or too long.")
    try:
        expressions = sqlglot.parse(query, read="postgres")
    except SqlglotError as exc:
        raise AppError(400, "invalid_query", "Query could not be parsed.") from exc
    if len(expressions) != 1 or not isinstance(expressions[0], exp.Select):
        raise AppError(400, "invalid_query", "Only a single SELECT statement is allowed.")
    statement = expressions[0]
    if statement.args.get("into") or any(
        isinstance(node, (exp.Insert, exp.Update, exp.Delete, exp.Create, exp.Drop, exp.Command))
        for node in statement.walk()
    ):
        raise AppError(400, "invalid_query", "Only read-only SELECT statements are allowed.")
    return query.strip().rstrip(";")


def fingerprint(query: str, engine: str) -> str:
    """Normalize a query with sqlglot and replace literals with placeholders."""
    dialect = "mysql" if engine == "mysql" else "postgres"
    try:
        parsed = sqlglot.parse_one(query, read=dialect)
    except SqlglotError:
        parsed = None
    canonical = parsed.sql(dialect=dialect, normalize=True) if parsed is not None else query
    canonical = re.sub(r"'(?:''|[^'])*'", "?", canonical)
    canonical = re.sub(r"\b\d+(?:\.\d+)?\b", "?", canonical)
    return re.sub(r"\s+", " ", canonical).strip().lower()[:500]
