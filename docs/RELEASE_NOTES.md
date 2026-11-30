# Release notes

## v1.0.0

Date: 2026-11-29

First general release of SchemaSentinel. The platform audits PostgreSQL and MySQL over read-only connections and renders Spanish UI and user-facing reports from Spanish analyzer strings.

All verifiable figures are sourced from [PROJECT_FACTS.md](PROJECT_FACTS.md).

### Phase summary

- Phase 1, Foundations: monorepo, Docker Compose stack, configuration, Alembic migrations, authentication, organizations, RBAC and encrypted connection CRUD.
- Phase 2, Connectors: abstract connector, PostgreSQL and MySQL implementations, introspection, snapshots and the data dictionary endpoint.
- Phase 3, Analyzers: plugin registry, `Analyzer` protocol, design-smell and indexing rules, with unit tests per rule.
- Phase 4, Data quality and PII: declarative YAML rules, Argentine identifier validators, secure sampling and masked evidence only.
- Phase 5, Performance and maintenance: slow-query normalization with sqlglot, EXPLAIN parsing, bloat estimates and statistics rules.
- Phase 6, Orchestration: category scoring, ARQ scan worker, WebSocket progress, schema diff, score trends and HTML/PDF/XLSX reports.
- Phase 7, Frontend: Spanish single-page UI with dark and light themes, React Query data layer, charts, schema graph and Monaco-based YAML rule editor.
- Phase 8, Scheduler, alerts and CLI: cron scans, SMTP and webhook alerts, and the standalone `sentinel scan` CLI.
- Phase 9, Polish: deterministic demo documentation, static sample report, bilingual README, rules catalog, security and commercial docs, ADRs 0006 to 0009 and the MIT license.

### Operational notes

- Start locally with `docker compose up --build`, then open the API at `http://localhost:8000` and the UI at `http://localhost:5173`.
- The metadata database does not seed application users. Create the first user through `POST /api/v1/auth/register`; demo databases expose `demo_ro` read-only roles.
- Rule behavior, evidence and advisory SQL are documented in `docs/RULES_CATALOG.md`.
- Security boundaries, read-only role scripts and Fernet rotation are documented in `docs/SECURITY.md`.
- The standalone CLI currently implements `scan`; there is no `diff` subcommand.

### Verification

- Backend default tests (158) run on units and in-memory SQLite and do not need Docker; 8 tests marked `integration` require Docker/testcontainers.
- Backend checks pass with Ruff, mypy and pytest; combined coverage is 84.24% per the CI artifact. See `docs/PROJECT_FACTS.md`.
- Frontend checks pass with ESLint, TypeScript, Vitest (4 tests) and Vite build.
- CI runs 7 jobs (backend, integration, coverage, frontend, docker, smoke, secrets); the Docker daemon is required locally only for integration and smoke checks.

### Known limitations

- Suggested SQL is advisory text only. SchemaSentinel never auto-executes it, validates its business impact or rolls it back.
- EXPLAIN and digest-based rules depend on engine features and permissions being available on the target database.
- MySQL maintenance statistics are less granular than PostgreSQL dead-tuple statistics, so some MNT rules use conservative thresholds.
- Sample reports under `docs/samples` are real CI-generated artifacts from synthetic demo databases; the demo GIF is not included in this release.
- PDF rendering prefers WeasyPrint and falls back to a minimal native-library-free PDF when Pango libraries are unavailable.
- Digest rules need engine extensions/permissions, `IDX003` has no populated index-usage input in API scans, `SEC001`–`SEC003` are future work, the CLI only implements `scan`, organization white-label rendering is future work, and EXPLAIN plans are synthesized by the scanner. The complete list is in the README.
