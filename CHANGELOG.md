# Changelog

All notable changes to this project are documented here. Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Verifiable figures come from [docs/PROJECT_FACTS.md](docs/PROJECT_FACTS.md).

## [Unreleased]

No unreleased changes.

## [1.0.0] - 2026-11-29

### Added

- Foundations: Docker Compose stack, configuration, Alembic migrations, authentication, organizations, RBAC and Fernet-encrypted connection CRUD.
- Read-only PostgreSQL and MySQL connectors with introspection, bounded runtime evidence, snapshots and a data dictionary endpoint.
- Analyzer registry with 40 cataloged rule IDs and 36 registered plugins across indexes, design, data quality, PII, performance and maintenance.
- Category scoring, ARQ scan worker, WebSocket progress, schema diff, score trends and HTML/PDF/XLSX reports.
- Spanish single-page frontend with light/dark themes, React Query, charts, schema graph and a Monaco-based YAML rule editor.
- Scheduler, SMTP/webhook alerts, standalone `sentinel scan` CLI, deterministic demo databases and seven GitHub Actions jobs.
- Project facts, bilingual README, demo storyboard, commercial package, CV entry, sample reports and static landing page.

### Verified

- CI run 46348266005 on commit `160ea6f`: 7/7 jobs succeeded.
- 158 default backend tests, 8 Docker integration tests, 4 frontend tests; combined coverage 84.24% from the CI XML artifact.
- Demo smoke: PostgreSQL 23.40 flawed → 100.00 clean (104 → 0 findings); MySQL 35.65 → 100.00 (80 → 0 findings).
- Real HTML/PDF/XLSX reports generated from synthetic demo databases are committed under `docs/samples/`.

### Changed

- Release documentation and commercial material now reference `docs/PROJECT_FACTS.md` as the single source of truth.
- README quick start matches the exact Compose command used by the CI smoke job.

### Known limitations

- PostgreSQL and MySQL only; digest rules require `pg_stat_statements`/`performance_schema` grants and are reported as `not_analyzed` when unavailable.
- `IDX003` has no populated index-usage input in API scans; `SEC001`–`SEC003` are future work; suggested SQL is advisory and never auto-executed.
- CLI implements only `scan`; organization white-label rendering is future work; EXPLAIN plans are synthesized by the scanner; PDF has a minimal fallback.
- The demo GIF and public landing deployment are pending developer action.

[Unreleased]: https://github.com/valen-vernier/schemasentinel/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/valen-vernier/schemasentinel/releases/tag/v1.0.0
