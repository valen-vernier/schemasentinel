# ADR-0007: WebSocket scan progress transport

- Status: Accepted
- Date: 2026-11-29

## Context

The UI needs live stage updates during long audits. Polling adds unnecessary REST traffic and server-sent events would require a separate channel from the existing FastAPI and Redis stack.

## Decision

Use native WebSocket at `/api/v1/ws/scans/{scan_id}/progress`, authorized with a short-lived JWT supplied in the `token` query parameter. The API polls scan state while the worker writes stage, progress and score updates to the metadata database. Clients reconnect and receive the latest stored state.

## Consequences

Reverse proxies must allow WebSocket upgrades. Query-string JWTs are short-lived and rejected with close code 4401 when missing or invalid. Metadata database state is the source of truth, so a worker or API restart does not lose the latest scan stage.
