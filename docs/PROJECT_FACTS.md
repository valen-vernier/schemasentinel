# Project facts

Single source of truth for verifiable numbers used in README, commercial material, CV, release notes and the landing page.

All figures below were obtained from code, the rule registry, a command executed on commit `160ea6fc3392487745951548a3f2e02d53a1ab98`, or CI artifacts from the green run below. Anything that cannot be verified this way is explicitly marked **unverified**.

## 1. Verification run and local checks

| Fact | Value | How obtained |
| --- | --- | --- |
| Audited commit | `160ea6fc3392487745951548a3f2e02d53a1ab98` (`master`) | `git show --format=fuller --no-patch HEAD` |
| CI run | <https://github.com/valen-vernier/schemasentinel/actions/runs/46348266005> | `gh run view 46348266005` |
| CI jobs | 7/7 success: `backend`, `integration`, `coverage`, `frontend`, `docker`, `smoke`, `secrets` | `gh api repos/valen-vernier/schemasentinel/commits/160ea6f/check-runs --paginate --jq '.check_runs[] | [.name,.status,.conclusion] | @tsv'` |
| Local Python | CPython 3.12.16 from `backend/.venv` (system Python is 3.11.9 and was not used) | `backend/.venv/Scripts/python.exe --version` |
| Local backend lint | Ruff check passed; Ruff format 99 files; mypy 70 source files, no issues | `.venv/Scripts/python -m ruff check .`, `-m ruff format --check .`, `-m mypy app` from `backend/` |
| Local backend tests | 158 passed, 8 deselected, 1 `InsecureKeyLengthWarning` from a short HMAC key in a unit test | `.venv/Scripts/python -m pytest -m "not integration" -q` from `backend/` |
| Frontend checks | ESLint passed, `tsc -b --noEmit` passed, 4/4 Vitest tests passed, Vite build passed (one chunk-size warning) | `npm run lint`, `npm run typecheck`, `npm run test`, `npm run build` from `frontend/` |
| Docker locally | Unavailable (`failed to connect to the docker API ... dockerDesktopLinuxEngine`); Docker results come from CI | `docker info --format '{{.ServerVersion}}'` |

The warning and the chunk-size warning are pre-existing and do not fail CI.

## 2. Rules, counted from code

Command used from `backend/`:

```bash
.venv/Scripts/python -c "from app.analyzers.base import get_analyzers,_REGISTRY; from collections import Counter; print('registry total',len(_REGISTRY)); [print(k,sum(v.category==k for v in _REGISTRY.values())) for k in sorted({v.category for v in _REGISTRY.values()})]; [print(e,len(get_analyzers(e)),dict(Counter(a.category for a in get_analyzers(e)))) for e in ('postgres','mysql')]"
```

| Category | Registered analyzer plugins | Catalog rule IDs emitted | Registered IDs |
| --- | ---: | ---: | --- |
| `indexes` | 5 | 5 | IDX001–IDX005 |
| `design` | 9 | 9 | DSN001–DSN009 |
| `data_quality` | 7 | 11 | DQ001–DQ005, DQ009–DQ010 registered; DQ006–DQ008 and DQ011 emitted by `validate_rule` |
| `pii` | 6 | 6 | PII001–PII006 |
| `performance` | 5 | 5 | PERF001–PERF005 |
| `maintenance` | 4 | 4 | MNT001–MNT004 |
| **Total** | **36** | **40** | — |

- PostgreSQL: 36 analyzers. MySQL: 34 analyzers (`MNT002` and `MNT003` are PostgreSQL-only).
- The registry lives in `backend/app/analyzers/base.py:170-205`; built-ins are loaded from `design`, `indexes`, `maintenance`, `performance`, `pii` and `quality` at `backend/app/analyzers/base.py:174-182`.
- DQ format/cardinality IDs are mapped in `backend/app/analyzers/base.py:90-105` and emitted by `backend/app/analyzers/quality.py` + `backend/app/quality/validators.py`.
- `SEC001`–`SEC003` are documented as future work and are not registered (`docs/RULES_CATALOG.md:93-95`).

## 3. Tests, counted from code

Commands used from `backend/`:

```bash
.venv/Scripts/python -m pytest --collect-only -q -m "not integration"
.venv/Scripts/python -m pytest --collect-only -q -m integration
.venv/Scripts/python -m pytest --collect-only -q tests/unit
.venv/Scripts/python -m pytest --collect-only -q tests/integration
.venv/Scripts/python -m pytest --collect-only -q tests/unit/test_rule_matrix.py
```

| Suite | Count | Notes | Source |
| --- | ---: | --- | --- |
| Backend default suite | 158 | 146 `tests/unit` + 12 SQLite API tests from `tests/integration`; 8 Docker tests deselected | `158 passed, 8 deselected` and collection output |
| Backend Docker integration | 8 | Marked `integration`; requires Docker/testcontainers | `8/166 tests collected (158 deselected)` |
| Backend total collected | 166 | 158 + 8 | `158/166 tests collected (8 deselected)` |
| Rule matrix | 81 | 80 positive/negative parametrizations + 1 catalog-coverage check | `81 tests collected` |
| Frontend Vitest | 4 | 4 files, 4 tests | `npm run test` in `frontend/` |

## 4. Coverage, from CI artifacts

Artifacts downloaded with `gh run download 46348266005 --dir <temp-dir>`.

| Measure | Value | How obtained |
| --- | ---: | --- |
| Unit coverage | 83.82% (2983/3559 statements) | `backend-coverage-reports/unit.json`, `totals.percent_covered` |
| Integration coverage | 53.02% (1887/3559 statements) | `integration-coverage-reports/integration.json`, `totals.percent_covered` |
| Combined coverage | 84.24% (2998/3559 lines) | `combined-coverage-xml/coverage.xml`, root attribute `line-rate="0.8424"` |

CI enforces `--cov-fail-under=80` for the backend job (`.github/workflows/ci.yml:41`); that threshold was not changed.

## 5. Demo smoke facts, from CI artifacts

Source: `smoke-reports/smoke-summary.json` from <https://github.com/valen-vernier/schemasentinel/actions/runs/46348266005>, produced by `python scripts/smoke.py --no-start --artifacts-dir artifacts/smoke-reports --summary-json artifacts/smoke-summary.json --timeout 300`. The four demo databases are synthetic.

| Engine | Variant | Score | Findings | Findings by category | `not_analyzed` |
| --- | --- | ---: | ---: | --- | --- |
| PostgreSQL | flawed (`problematic`) | 23.40 | 104 | data_quality=11, design=42, indexes=21, maintenance=16, performance=2, pii=12 | empty |
| MySQL | flawed (`problematic`) | 35.65 | 80 | data_quality=11, design=42, indexes=5, maintenance=5, performance=5, pii=12 | empty |
| PostgreSQL | clean | 100.00 | 0 | none | empty |
| MySQL | clean | 100.00 | 0 | none | empty |

Downloaded report sizes from the same summary: PostgreSQL flawed HTML 24611 B, PDF 18056 B, XLSX 12516 B; MySQL flawed HTML 18381 B, PDF 16700 B, XLSX 11351 B; PostgreSQL clean PDF 4969 B; MySQL clean PDF 4969 B. All are non-empty and were copied unchanged into `docs/samples/`.

Smoke assertions in `scripts/smoke.py` (unchanged at HEAD): flawed score inclusive `[20.0, 90.0]` (`:34`, `:868`), clean score `[95.0, 100.0]` (`:35`, `:865`), zero performance findings on clean scans (`:553-559`), all six categories present across flawed scans (`:21`, `:652-661`, `:904`), all DQ001–DQ011 present in flawed scans (`:33`, `:575-581`, `:871`), PERF001/PERF002 evaluated (`:562-572`, `:863`), and non-empty HTML/PDF/XLSX downloads with content-type prefixes (`:38-42`, `:624-632`, `:875-885`).

## 6. Declared technology versions

| Component | Version constraint / image | Source |
| --- | --- | --- |
| Python | `>=3.12`; Docker `python:3.12-slim` | `backend/pyproject.toml:5`, `backend/Dockerfile:1` |
| FastAPI | `>=0.115,<1.0` | `backend/pyproject.toml:7` |
| SQLAlchemy | `>=2.0,<3.0` | `backend/pyproject.toml:11` |
| Alembic | `>=1.13,<2.0` | `backend/pyproject.toml:12` |
| ARQ | `>=0.25,<1.0` | `backend/pyproject.toml:24` |
| Redis client / server | `redis>=5.0,<7.0`; `redis:7-alpine` | `backend/pyproject.toml:25`, `docker-compose.yml:20-21` |
| Typer | `>=0.12,<1.0` | `backend/pyproject.toml:23` |
| sqlglot | `>=25,<45` | `backend/pyproject.toml:18` |
| WeasyPrint | `>=62,<70` | `backend/pyproject.toml:20` |
| openpyxl | `>=3.1,<4.0` | `backend/pyproject.toml:21` |
| pytest | `>=8.3,<10.0` | `backend/pyproject.toml:32` |
| React / React DOM | `^19.0.0` | `frontend/package.json:20-21` |
| TypeScript | `~5.7.2` | `frontend/package.json:43` |
| Vite | `^6.0.5` | `frontend/package.json:45` |
| Tailwind CSS | `^3.4.17` | `frontend/package.json:42` |
| Vitest | `^3.0.0` | `frontend/package.json:46` |
| Node build image | `node:20-alpine` | `frontend/Dockerfile:1` |
| Metadata / demo PostgreSQL | `postgres:16-alpine` | `docker-compose.yml:4-5` |
| Demo MySQL | `mysql:8.0` | `docker-compose.yml:98-99` |

## 7. License

MIT. Verified in `LICENSE:1-21`. The choice is justified in `docs/adr/0004-license.md` and `docs/adr/0006-license-rationale.md`; no new license ADR is required for v1.0.0.

## 8. Explicitly unverified

- Suggested commercial prices and the 48-hour audit timeline are commercial proposals supplied by the project owner, not measurements from code or CI; they are labelled as suggestions in `docs/commercial/`.
- Previous ARS price conversions were indicative only and are not reproduced here: current FX is **unverified**.
- The demo GIF has not been recorded; the recording storyboard exists but the asset is **unverified/absent**.
- Landing page deployment URL and LinkedIn publication dates are **unverified** until the developer publishes them.
- CI status for documentation commits made after `160ea6f` is **unverified** until a new run completes.

## 9. Refresh procedure

1. Run the local commands in sections 1–3.
2. Download the latest green CI artifacts: `gh run download <run-id> --dir <temp-dir>`.
3. Re-read `smoke-summary.json` and the coverage JSON/XML as shown above.
4. Update this file first, then propagate numbers to README, `docs/COMMERCIAL.md`, `docs/commercial/`, `docs/CV_ENTRY.md`, `docs/RELEASE_v1.0.0.md` and `/landing`.
