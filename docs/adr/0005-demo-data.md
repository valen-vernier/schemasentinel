# ADR-0005: Deterministic demo datasets

- Status: Accepted
- Date: 2026-11-29

## Context

Demo databases must produce believable findings and reproducible sample reports across CI runs
and local machines.

## Decision

PostgreSQL and MySQL init scripts create ~25 tables with a fixed random seed, tens of thousands
of rows and intentionally seeded defects. A committed script exports a sanitized sample report.

## Consequences

Seed sizes are bounded so `docker compose up --build` stays practical. The data is synthetic;
no credentials beyond demo roles are committed.
