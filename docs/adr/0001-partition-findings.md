# ADR-0001: Partition findings by month

- Status: Accepted
- Date: 2026-11-29

## Context

Findings grow linearly with scan count and retention. Nearly all reads target one scan or a short
time window; old findings are archived or deleted in bulk.

## Decision

`app.findings` is range-partitioned by `created_at` with monthly partitions plus a default
partition. A composite index `(scan_id, severity, created_at)` supports report queries.

## Consequences

Alembic migrations must create and attach partitions explicitly. A maintenance job pre-creates
the next three months. Cross-month aggregation is still possible but slower; trend charts read
the materialized view instead.
