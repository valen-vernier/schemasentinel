# Architecture

SchemaSentinel audits *external* databases through read-only connections and stores metadata,
snapshots, findings and reports in its own PostgreSQL metadata database.

## System diagram

```mermaid
flowchart TB
  U[User / API client] --> FE[React 19 SPA]
  FE -->|JWT + REST| API[FastAPI]
  FE <-->|WS /api/v1/ws/scans/id/progress| API
  API --> META[(PostgreSQL 16 metadata)]
  API --> REDIS[(Redis)]
  API -->|enqueue| REDIS
  REDIS --> W[ARQ worker]
  W --> META
  W --> C{Connector factory}
  C --> PG[(Target PostgreSQL)]
  C --> MY[(Target MySQL)]
  W --> AN[Analyzer plugins]
  AN --> SC[Scoring engine]
  SC --> META
  W --> RP[Report renderer HTML/PDF/XLSX]
  RP --> META
  CLI[Typer CLI] --> C
```

Scan stages stored in metadata and streamed over WebSocket: `connecting → introspecting → analyzing:<rule_id> → scoring → reporting → done`.

## Runtime components

| Component | Responsibility |
| --- | --- |
| API | Auth, organizations, connections (CRUD + test), scans, findings, reports, schedules, WebSocket. |
| Worker | ARQ jobs `run_scan`, `run_due_schedules` and `heartbeat`; alert delivery runs at scan completion. Never executes suggested SQL. |
| Metadata DB | 3NF relational model, JSONB snapshots, partitioned findings, score-trend materialized view. |
| Redis | ARQ queue and short-lived rate-limit counters; scan progress is read from the metadata DB. |
| Frontend | Spanish UI, dark/light, React Query data layer, Recharts, React Flow, Monaco. |
| Demo DBs | PostgreSQL + MySQL with intentionally bad schemas/data for realistic audits. |

## Metadata data model (3NF)

```text
organizations (id, name, slug, white_label JSONB, created_at)
memberships (id, org_id → organizations, user_id → users, role, unique(org_id,user_id))
users (id, email unique, password_hash, is_active, created_at)
roles: viewer | analyst | admin  (per-organization membership role)

connections (id, org_id, name, engine, host, port, database_name, username,
              secret_envelope JSONB, ssl_mode, created_by,
             last_tested_at, is_active)
scans (id, org_id, connection_id, status, stage, progress, score, started_at,
       finished_at, triggered_by, snapshot_id, error JSONB)
snapshots (id, org_id, connection_id, captured_at, schema_json JSONB)
findings (id, scan_id, rule_id, category, severity, object_ref, title, description,
          evidence JSONB, recommendation, suggested_sql, status, created_at)
   PARTITION BY RANGE (created_at) monthly
score_categories (scan_id, category, score, penalty, primary key(scan_id,category))
data_dictionary (id, snapshot_id, schema_name, table_name, column_name, data_type,
                 nullable, pii_kind, stats JSONB)
rule_configs (id, org_id, rule_id, enabled, severity_override, config JSONB)
quality_rules (id, org_id, connection_id, name, object_ref, rule_kind, config YAML→JSONB)
schedules (id, connection_id, cron, enabled, next_run_at, alert_threshold, created_by)
alerts (id, schedule_id|org_id, channel, target, enabled)
alert_events (id, scan_id, channel, status, payload JSONB, created_at)
reports (id, scan_id, format, storage_path, created_by, created_at)
audit_log (id, org_id, actor_id, action, object_type, object_id, metadata JSONB, created_at)
   populated by DB trigger + service layer
```

Enums are stored as `VARCHAR` + `CHECK` so they can evolve without native ENUM migrations.
All IDs are UUID v4 generated in Python. Every tenant-scoped table has `(org_id, id)` or
`(org_id, created_at)` indexes; every child table has an index on its FK columns.

### Index design decisions

| Index | Justification |
| --- | --- |
| `ix_memberships_user_id` | Role resolution on every authenticated request (`WHERE user_id = ?`). |
| `ix_connections_org_id_active` | Connection list filtered by organization and `is_active`. |
| `ix_scans_connection_started` | Trend queries and `LAG()` window over the latest scans of a connection. |
| `ix_findings_scan_severity` | Report/UI query `WHERE scan_id=? ORDER BY severity, created_at`. |
| `ix_findings_object_ref` (GIN trigram optional) | Cross-scan drill-down by `schema.table.column`. |
| `ix_audit_log_org_created` | Audit trail browsing with time range per organization. |
| `mv_score_trends` (materialized view, unique index on `(connection_id, scan_id)`) | `REFRESH CONCURRENTLY` after each scan; serves trend charts without scanning findings. |

`findings` is range-partitioned by month on `created_at`. Partitioning keeps hot scans small,
allows cheap archival of old audits and matches the dominant query pattern (one scan or one
month at a time). A default partition catches out-of-range inserts.

## Analyzer contract

```python
class Analyzer(Protocol):
    rule_id: str
    category: str
    severity: Severity
    supported_engines: frozenset[Engine]
    def run(self, context: ScanContext) -> list[FindingDraft]: ...
```

A `@register_analyzer` decorator adds implementations to a global registry; `get_analyzers(engine)`
returns enabled instances. `FindingDraft` is converted to a persisted `Finding` before scoring,
reports, the UI and the diff service consume it. Every rule is documented in `docs/RULES_CATALOG.md`.

## Security boundaries

- Fernet-encrypted credentials; keys from `SENTINEL_FERNET_KEYS`, rotation procedure in `SECURITY.md`.
- Target connections must pass `verify_read_only`; superuser and write-capable roles are rejected.
- SSRF protection: host resolution + configurable allow/deny CIDR lists before every connection.
- Reads run in `READ ONLY` transactions with `statement_timeout`, `idle_in_transaction_session_timeout`
  (PG) / `MAX_EXECUTION_TIME` (MySQL) and hard row caps.
- PII evidence is masked; raw sampled values never reach metadata DB, logs or reports.
- Suggested remediation SQL is rendered as text only; there is no execution path for it.

See `docs/SECURITY.md` for the threat model.

## Decisions

Recorded in `docs/adr/`:
- ADR-0001 partition findings by month.
- ADR-0002 use Fernet with envelope versioning for credentials.
- ADR-0003 declarative YAML for data-quality rules.
- ADR-0004 MIT license for the core platform.
- ADR-0005 PostgreSQL 16 + MySQL 8 demo datasets with deterministic seeds.
