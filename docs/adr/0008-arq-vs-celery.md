# ADR-0008: ARQ versus Celery for scan jobs

- Status: Accepted
- Date: 2026-11-29

## Context

Scans are async Python 3.12 jobs backed by the existing Redis instance. Celery is mature but adds brokers, result backends and configuration surface. ARQ is async-native and fits the FastAPI worker model.

## Decision

Use ARQ for `run_scan`, scheduled-scan cron enqueueing and heartbeat. Alert delivery happens synchronously at the end of `run_scan` through the alert service, keeping SMTP and webhook side effects beside the score-drop decision. Keep jobs idempotent, bounded by timeouts and instrumented with structured logs instead of adopting Celery-specific tooling.

## Consequences

Dependencies and operational setup stay small. The team gives up Celery's ecosystem, so retries, cron behavior and monitoring dashboards must be implemented and tested explicitly. Redis remains a single point of failure unless deployed with redundancy.
