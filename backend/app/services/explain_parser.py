"""EXPLAIN plan text parser used by performance analyzers."""

from __future__ import annotations

import re

from app.connectors.base import ExplainResult

_NODE_RE = re.compile(r"(?:->\s*)?([A-Z][A-Za-z ]+)\s+\(cost=")
_MYSQL_TYPE_RE = re.compile(r"'type':\s*'([A-Za-z_]+)'")
_ROWS_RE = re.compile(r"rows=(\d+)")


def parse_explain_text(plan: str) -> ExplainResult:
    """Extract node types and estimated rows from engine-specific EXPLAIN output."""
    nodes = [match.group(1).split(" on ")[0].strip() for match in _NODE_RE.finditer(plan)]
    if not nodes:
        nodes = [match.group(1) for match in _MYSQL_TYPE_RE.finditer(plan)]
    if "Seq Scan" in plan or "Index Scan" in plan:
        nodes = [node for node in nodes if node in {"Seq Scan", "Index Scan", "Index Only Scan"}]
    rows_match = _ROWS_RE.search(plan)
    estimated_rows = int(rows_match.group(1)) if rows_match else 0
    return ExplainResult(plan_text=plan, node_types=tuple(nodes), estimated_rows=estimated_rows)
