# Draft GitHub Release — v1.0.0

> **DRAFT — not published.** Publish only after CI is green on the commit that will be tagged. All numbers come from [PROJECT_FACTS.md](PROJECT_FACTS.md).

## Title

SchemaSentinel v1.0.0 — read-only database audits with Spanish reports

## Body

SchemaSentinel is a database health, data quality and governance auditing platform for **PostgreSQL and MySQL**. It connects with a read-only role, scans the schema and bounded runtime evidence, and produces a Spanish (es-AR) report with a 0–100 health score, prioritized findings and advisory SQL. Suggested SQL is rendered as text only: SchemaSentinel never executes it.

### Included

- Foundations: FastAPI, SQLAlchemy 2, Alembic, JWT auth, organizations/RBAC, encrypted connections and a PostgreSQL metadata database.
- Read-only connectors, introspection, snapshots, data dictionary and bounded sampling with masked evidence.
- 40 cataloged rule IDs (36 registered analyzer plugins) across indexes, design, data quality, PII, performance and maintenance.
- Scoring, ARQ worker, WebSocket progress, schema diff, trends and HTML/PDF/XLSX reports.
- React 19 + TypeScript frontend, scheduler, SMTP/webhook alerts, standalone Typer CLI and deterministic demo databases.
- Seven CI jobs: backend, integration, coverage, frontend, docker, smoke and full-history secret scan.

### Verified demo results

Synthetic demo databases, CI run 46348266005 at `160ea6f`:

| Engine | Flawed demo | Clean demo | Findings (flawed → clean) |
| --- | ---: | ---: | --- |
| PostgreSQL | 23.40 | 100.00 | 104 → 0 |
| MySQL | 35.65 | 100.00 | 80 → 0 |

Real generated reports: [PostgreSQL flawed](https://github.com/valen-vernier/schemasentinel/blob/master/docs/samples/postgres_flawed_report.pdf) · [MySQL flawed](https://github.com/valen-vernier/schemasentinel/blob/master/docs/samples/mysql_flawed_report.pdf) · [PostgreSQL clean](https://github.com/valen-vernier/schemasentinel/blob/master/docs/samples/postgres_clean_report.pdf) · [all samples](https://github.com/valen-vernier/schemasentinel/blob/master/docs/samples/README.md).

### Verification

- CI: 7/7 jobs succeeded on `160ea6f`.
- Backend: 158 default tests, 8 Docker integration tests; Ruff, Ruff format and mypy clean.
- Frontend: 4 Vitest tests, ESLint, TypeScript and Vite build clean.
- Combined coverage: 84.24% from `combined-coverage-xml/coverage.xml`.

### Supported engines

PostgreSQL 16 and MySQL 8.0 targets; the metadata database is PostgreSQL 16.

### Known limitations

- Digest rules need `pg_stat_statements` (PostgreSQL) or `performance_schema` digest consumer (MySQL) plus narrow grants; otherwise PERF001/PERF002 are recorded as `not_analyzed`.
- `IDX003` has no populated index-usage input in API scans; `SEC001`–`SEC003` are future work.
- Suggested SQL is advisory, not impact-validated and never auto-executed.
- The CLI implements only `scan`; schema diff is available via API. Organization white-label rendering is future work.
- EXPLAIN plans are synthesized by the scanner; PDF has a minimal fallback when Pango libraries are missing.
- Demo GIF and public landing deployment are pending.

### Quick start

```bash
git clone https://github.com/valen-vernier/schemasentinel.git
cd schemasentinel
cp .env.example .env
# set JWT_SECRET and SENTINEL_FERNET_KEYS
docker compose up --build -d --wait --wait-timeout 300
```

Create the first user with `POST /api/v1/auth/register`, then sign in at `http://localhost:5173`. See the [README](https://github.com/valen-vernier/schemasentinel/blob/master/README.md) and [PROJECT_FACTS.md](https://github.com/valen-vernier/schemasentinel/blob/master/docs/PROJECT_FACTS.md).

### License

MIT. Justified in ADR-0004 and ADR-0006.

## Maintainer note

The annotated tag was **not** created in this session: new documentation commits were added after the verified green CI run, and a historical smoke-bound relaxation was found in `fe226e6` (restored in `d8ec045`). Push the commits, wait for CI to be green on the final HEAD, confirm no bounds changed, then tag.
