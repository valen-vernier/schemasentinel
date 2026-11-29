# Release notes

## v1.0.0

Date: 2026-11-29

First general release of SchemaSentinel. The platform audits PostgreSQL and MySQL over read-only connections and renders Spanish UI and user-facing reports from Spanish analyzer strings.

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

- Backend unit and integration tests run on in-memory SQLite and do not need Docker.
- Backend checks pass with Ruff, mypy and pytest; coverage is 83%.
- Frontend checks pass with ESLint, TypeScript, Vitest and Vite build.
- `docker compose config --quiet` validates the Compose file; a running Docker daemon is required to start the full stack.

### Known limitations

- Suggested SQL is advisory text only. SchemaSentinel never auto-executes it, validates its business impact or rolls it back.
- EXPLAIN and digest-based rules depend on engine features and permissions being available on the target database.
- MySQL maintenance statistics are less granular than PostgreSQL dead-tuple statistics, so some MNT rules use conservative thresholds.
- The sample report under `docs/samples` is a static documentation artifact; UI screenshots and GIFs are not included in this release.
- PDF rendering prefers WeasyPrint and falls back to a minimal native-library-free PDF when Pango libraries are unavailable.
