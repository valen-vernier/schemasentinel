# ADR-0003: Declarative YAML for data-quality rules

- Status: Accepted
- Date: 2026-11-29

## Context

Analysts need to express null ratios, candidate keys, ranges, formats and outliers without
changing Python code. Rule definitions must be portable between scans and reviewable in git.

## Decision

Built-in checks live in Python; user-defined checks are YAML documents stored as normalized
JSONB in `data_dictionary`/`quality_rules`. The YAML schema is validated with Pydantic on write,
then translated into parameterized SQL by the data-quality engine.

## Consequences

No arbitrary SQL is accepted from YAML — only a fixed set of `rule_kind` values with typed
parameters. This keeps the read-only guarantee intact.
