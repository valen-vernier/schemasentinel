# ADR-0005: Deterministic demo datasets

- Status: Accepted
- Date: 2026-11-29

## Context

Demo databases must produce believable findings and reproducible sample reports across CI runs
and local machines.

## Decision

PostgreSQL and MySQL init scripts create 28 tables and about 128,000 rows from deterministic
SQL hashes with no `RAND()` call. They seed design and data-quality defects described in
`demo/README.md`. A static, fictional sample report is committed under `docs/samples`.

## Consequences

Seed sizes are bounded so `docker compose up --build` stays practical. The data is synthetic;
no credentials beyond demo roles are committed.
