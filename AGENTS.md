# AGENTS.md

SchemaSentinel — database health, quality and governance audits for PostgreSQL and MySQL.

## Language and style

- Product UI and user-facing reports: Spanish (es-AR). Code, comments, commits and developer docs: English.
- README is bilingual, Spanish first.
- Conventional Commits in English (`feat:`, `fix:`, `test:`, `docs:`, `chore:`, `refactor:`).
- Python 3.12, full type hints, docstrings on public functions/classes. No `Any` at domain boundaries.
- TypeScript strict, no `any`; use `unknown` and narrow.
- One concept per module; small, testable functions. Prefer standard library over extra dependencies.
- Never log secrets, DSNs with passwords, sampled PII rows or raw connection credentials.

## Commands

All commands run from the repository root unless noted.

```bash
make help                 # list targets
make dev-up               # docker compose up --build
make dev-down             # docker compose down -v
make backend-install      # install backend + dev extras into backend/.venv
make backend-test         # unit and SQLite API tests with coverage (>=80%)
make backend-test-integration # Docker/testcontainers connector tests
make coverage-report      # separate unit.json and integration.json coverage reports
make backend-lint         # ruff check + ruff format --check + mypy
make alembic              # alembic upgrade head
make frontend-install     # npm ci
make frontend-test        # vitest run
make frontend-check       # eslint + tsc + vitest + build
make seed-demo            # load demo PostgreSQL and MySQL data
make smoke                # full-stack smoke test against Docker Compose
python scripts/smoke.py --no-start --artifacts-dir artifacts/smoke-reports --summary-json artifacts/smoke-summary.json
python scripts/combine_coverage.py --unit coverage-data/unit/.coverage.unit --integration coverage-data/integration/.coverage.integration --output coverage-reports/coverage.xml
make secret-scan          # full-history secret scan
make ci                   # lint, default tests, frontend checks and secret scan
```

Backend from `backend/`:

```bash
.venv/Scripts/python -m pytest --cov=app --cov-report=term-missing  # Windows; excludes integration
.venv/bin/python -m pytest --cov=app --cov-report=term-missing      # POSIX; excludes integration
.venv/Scripts/python -m pytest -m integration                       # Windows; Docker only
.venv/Scripts/python -m ruff check .
.venv/Scripts/python -m ruff format --check .
.venv/Scripts/python -m mypy app
.venv/Scripts/alembic upgrade head
```

Frontend from `frontend/`: `npm run dev`, `npm run lint`, `npm run typecheck`, `npm run test`, `npm run build`.

CLI: `python -m app.cli scan --dsn ... --engine postgres --format pdf --out report.pdf`.

## Phase plan

1. **Foundations** — monorepo, Compose, config, auth/RBAC, organizations, encrypted connection CRUD, Alembic, CI skeleton.
2. **Connectors** — abstract connector, Postgres/MySQL implementations, introspection, snapshots, data dictionary endpoint.
3. **Analyzers** — plugin registry, design smells, indexing rules, tests.
4. **Data quality / PII** — declarative YAML rules, validators, secure sampling, masked evidence only.
5. **Performance / maintenance** — slow query normalization, EXPLAIN parsing, bloat and vacuum rules.
6. **Orchestration** — scoring, ARQ scan worker, WebSocket progress, schema diff, trends, HTML/PDF/XLSX reports.
7. **Frontend** — all screens listed in the product specification.
8. **Scheduler / alerts / CLI** — cron scans, SMTP + webhook alerts, standalone CLI.
9. **Polish** — demo seed, sample reports, bilingual README, commercial docs, rules catalog, ADRs, license, v1.0.0 notes.

Each phase ends with tests + linters green, an atomic commit, and a short status summary.

## Conventions

- FastAPI routers are thin: `router → service → repository`. Services own transactions.
- Scan creation persists a queued scan and enqueues `run_scan` in ARQ before returning 202.
- Compose uses a shared dev-only Fernet key so the API and worker decrypt the same credentials.
- Settings come from environment / `.env` via `pydantic-settings`; no secrets in the repository.
- Alembic is the only source of DDL; never `create_all()` outside tests.
- PostgreSQL metadata sessions set `search_path=app` so unqualified ORM queries resolve to Alembic-managed tables.
- Snapshots persist bounded runtime evidence (samples, stats, query digests and EXPLAIN plans) for analyzers.
- All HTTP errors use RFC 7807-style problem details (`type`, `title`, `status`, `detail`, `code`).
- JSON structured logging with `structlog`-compatible plain dict output to stdout.
- Connectors only execute `SELECT`/catalog queries inside read-only transactions with statement timeouts and row caps.
- Sampling stores counts, patterns and masked examples — never raw values.
- Suggested SQL is advisory and is never executed by SchemaSentinel.
- Ambiguous decisions go to `docs/adr/`; work continues without blocking.

## Status

- Step 1 (AGENTS.md + ARCHITECTURE.md): complete.
- Phase 1: complete (`a53f89e`).
- Phase 2: complete (read-only connectors, introspection, snapshots, data dictionary).
- Phase 3: complete (analyzer registry, design and index rules, draft analysis endpoint).
- Phase 4: complete (declarative YAML quality rules, validators, masked PII analyzers).
- Phase 5: complete (slow-query, EXPLAIN, bloat and maintenance analyzers).
- Phase 6: complete (scoring, ARQ job, WebSocket progress, diff, trends, HTML/PDF/XLSX reports).
- Phase 7: complete (auth UI, dashboard, connections, scans, findings, diff, rules, reports, themes).
- Phase 8: complete (`1701b68`).
- Phase 9: complete (demo docs, static sample report, bilingual README, rules catalog, commercial docs, ADRs, MIT license).
- Verification hardening: complete locally; default pytest excludes Docker tests via the `integration` marker. `make backend-test-integration`, `make coverage-report` and `make smoke` require a running Docker daemon.
- CI source of truth: GitHub Actions runs backend, Docker integration, coverage, frontend, image build, full-stack smoke and full-history secret scanning on `master`.
