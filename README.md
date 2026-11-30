# SchemaSentinel

## Español

![backend CI](https://github.com/valen-vernier/schemasentinel/actions/workflows/ci.yml/badge.svg?branch=master&job=backend)
![integration CI](https://github.com/valen-vernier/schemasentinel/actions/workflows/ci.yml/badge.svg?branch=master&job=integration)
![smoke CI](https://github.com/valen-vernier/schemasentinel/actions/workflows/ci.yml/badge.svg?branch=master&job=smoke)
![combined coverage](https://img.shields.io/badge/combined%20coverage-84.75%25-brightgreen)
![license MIT](https://img.shields.io/badge/license-MIT-blue)

SchemaSentinel audita la salud, la calidad y la gobernanza de bases de datos PostgreSQL y MySQL mediante conexiones de solo lectura. Detecta problemas de índices, diseño, calidad de datos, PII, rendimiento y mantenimiento, y convierte cada hallazgo en un informe accionable.

Importa para PyMEs, agencias y consultores porque reemplaza los scripts SQL ad hoc y las revisiones manuales por auditorías repetibles: se puede explicar al cliente qué está mal, por qué importa y qué SQL sugiere aplicar el dueño de la base. La UI y los informes destinados al usuario están en español (es-AR); el código y la documentación de desarrollo están en inglés. El SQL sugerido nunca se ejecuta automáticamente.

### Inicio rápido

```bash
docker compose up --build
```

- API: `http://localhost:8000`
- UI: `http://localhost:5173`
- La metadata DB no crea usuarios de demostración. Registrá el primer usuario con `POST /api/v1/auth/register` y luego iniciá sesión en la UI con esas credenciales.
- Las bases de demostración exponen el rol de solo lectura `demo_ro` (PostgreSQL y MySQL).

El entorno levanta la metadata DB, Redis, API, worker ARQ, frontend y dos bases de demostración con defectos intencionales.

### CLI

```bash
cd backend
python -m app.cli scan --dsn 'postgresql://demo_ro:demo_ro@127.0.0.1:5432/demo' --engine postgres --format pdf --out report.pdf
```

Con el paquete instalado también está disponible `sentinel scan --dsn ... --engine postgres --format pdf --out report.pdf`. Nunca pongas contraseñas reales en ejemplos ni en logs; el DSN se pasa al proceso y no se imprime en la salida.

### Cómo funcionan las reglas

Cada regla es un `Analyzer` registrado con `@register_analyzer`. El registry filtra por motor, la regla recibe un `ScanContext` de solo lectura (snapshot, estadísticas y contadores muestreados) y devuelve `FindingDraft` unificados. Esos hallazgos alimentan el scoring por categoría, la UI, el diff y los informes HTML/PDF/XLSX. Las reglas de calidad de datos son declarativas (YAML) y los umbrales se pueden activar, desactivar o sobrescribir por organización. La evidencia guarda conteos, patrones y ejemplos enmascarados; nunca filas crudas de PII.

### Arquitectura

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

### Informe de ejemplo

El archivo [`docs/samples/sample-report.html`](docs/samples/sample-report.html) muestra la estructura del informe HTML con datos ficticios. Las capturas y los GIF se agregarán cuando existan artefactos reales; no se referencian archivos inexistentes.

### Agregar una regla en menos de 20 líneas

```python
from app.analyzers.base import FindingDraft, ScanContext, Severity, draft, register_analyzer


@register_analyzer
class MissingPrimaryKey:
    rule_id = "IDX006"
    category = "indexes"
    severity: Severity = "high"
    supported_engines: frozenset[str] = frozenset({"postgres", "mysql"})

    def run(self, context: ScanContext) -> list[FindingDraft]:
        return [
            draft(
                context,
                self.rule_id,
                self.category,
                self.severity,
                table.qualified_name,
                "Tabla sin clave primaria",
                "La tabla no tiene una clave primaria estable.",
                "Definir una clave primaria o una clave sustituta.",
            )
            for table in context.snapshot.tables.values()
            if not table.primary_key
        ]
```

### Pruebas y verificación

```bash
make backend-test          # unit tests + API SQLite, cobertura >=80%
make backend-test-integration  # contenedores Docker reales
make coverage-report       # informes JSON separados: unit.json e integration.json
make frontend-check        # lint, typecheck, Vitest con MSW y build
make secret-scan           # historial Git completo
python scripts/smoke.py    # extremo a extremo sin make; también funciona con stack ya iniciado
```

CI ejecuta `integration` y `smoke` en jobs separados con Docker preinstalado. Publica `combined-coverage-xml`, los reportes PDF/XLSX/HTML y `smoke-summary.json` con el score y los hallazgos por categoría de cada motor. `backend-test-integration`, `coverage-report` y `smoke` requieren Docker en ejecución; la suite por omisión excluye esas pruebas. La matriz positiva/negativa de cada regla está en [Rules test matrix](docs/RULES_TEST_MATRIX.md).

### Documentación

- [Arquitectura](docs/ARCHITECTURE.md)
- [Catálogo de reglas](docs/RULES_CATALOG.md)
- [Matriz de pruebas de reglas](docs/RULES_TEST_MATRIX.md)
- [Seguridad](docs/SECURITY.md)
- [Comercial](docs/COMMERCIAL.md)
- [Notas de versión](docs/RELEASE_NOTES.md)
- [ADR-0001: particionar findings](docs/adr/0001-partition-findings.md)
- [ADR-0002: Fernet con envelopes](docs/adr/0002-fernet-envelope.md)
- [ADR-0003: reglas de calidad declarativas](docs/adr/0003-declarative-quality-rules.md)
- [ADR-0004: licencia MIT](docs/adr/0004-license.md)
- [ADR-0005: datos demo deterministas](docs/adr/0005-demo-data.md)
- [ADR-0006: justificación de licencia](docs/adr/0006-license-rationale.md)
- [ADR-0007: transporte WebSocket](docs/adr/0007-websocket-transport.md)
- [ADR-0008: ARQ vs Celery](docs/adr/0008-arq-vs-celery.md)
- [ADR-0009: editor Monaco y tema white-label](docs/adr/0009-monaco-editor-and-theme-storage.md)

## English

SchemaSentinel audits database health, data quality and governance for PostgreSQL and MySQL over read-only connections. It detects indexing, design, data-quality, PII, performance and maintenance issues, then turns every finding into an actionable report.

It matters to SMEs, agencies and consultants because it replaces ad-hoc SQL scripts and manual reviews with repeatable audits: you can show a client what is wrong, why it matters and which SQL the database owner should review. The product UI and user-facing reports are Spanish (es-AR) strings in the analyzer source; code and developer documentation are English. Suggested SQL is never executed automatically.

### Quick start

```bash
docker compose up --build
```

- API: `http://localhost:8000`
- UI: `http://localhost:5173`
- The metadata database does not seed application users. Create the first one with `POST /api/v1/auth/register`, then sign in through the UI.
- Demo databases expose the `demo_ro` read-only role.

Compose starts the metadata DB, Redis, API, ARQ worker, frontend and two seed databases with intentionally bad schemas and data.

### CLI

```bash
cd backend
python -m app.cli scan --dsn 'postgresql://demo_ro:demo_ro@127.0.0.1:5432/demo' --engine postgres --format html --out report.html
```

With the installed package, `sentinel scan --dsn ... --engine postgres --format pdf --out report.pdf` is also available. Never put real passwords in examples or logs; the DSN is not printed by the CLI.

### How rules work

Each rule is an `Analyzer` registered with `@register_analyzer`. The registry filters by engine, the rule receives a read-only `ScanContext` (snapshot, statistics and sampled counters) and returns unified `FindingDraft` objects. Findings feed category scoring, the UI, diff and HTML/PDF/XLSX reports. Data-quality rules are declarative (YAML) and thresholds can be enabled, disabled or overridden per organization. Evidence stores counts, patterns and masked examples only; raw PII rows never leave the target.

### Architecture

The Mermaid diagram in the Spanish section is the canonical overview: REST + WebSocket frontend, FastAPI, ARQ worker, analyzer plugins, metadata DB, target connectors and a standalone CLI that connects directly to targets. Stage updates are `connecting → introspecting → analyzing:<rule_id> → scoring → reporting → done`.

### Sample report

[`docs/samples/sample-report.html`](docs/samples/sample-report.html) shows the HTML report layout with fictional data.

### Adding a rule in under 20 lines

See the Spanish section above; the example uses the current `app.analyzers.base` API and returns `FindingDraft` objects.

### Testing and verification

```bash
make backend-test          # unit and SQLite API tests, coverage >=80%
make backend-test-integration  # real Docker containers
make coverage-report       # separate JSON reports: unit.json and integration.json
make frontend-check        # lint, typecheck, Vitest with MSW and build
make secret-scan           # full Git history
python scripts/smoke.py    # standalone end-to-end check; also accepts --no-start
```

CI runs `integration` and `smoke` in separate jobs with Docker preinstalled. It publishes `combined-coverage-xml`, PDF/XLSX/HTML reports and `smoke-summary.json` with score and findings by category for each engine. `backend-test-integration`, `coverage-report` and `smoke` require a running Docker daemon; the default suite excludes those tests. The positive/negative matrix for every rule is in [Rules test matrix](docs/RULES_TEST_MATRIX.md).

### Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Rules catalog](docs/RULES_CATALOG.md)
- [Rules test matrix](docs/RULES_TEST_MATRIX.md)
- [Security](docs/SECURITY.md)
- [Commercial](docs/COMMERCIAL.md)
- [Release notes](docs/RELEASE_NOTES.md)
- [ADR-0001: partition findings](docs/adr/0001-partition-findings.md)
- [ADR-0002: Fernet envelope](docs/adr/0002-fernet-envelope.md)
- [ADR-0003: declarative quality rules](docs/adr/0003-declarative-quality-rules.md)
- [ADR-0004: MIT license](docs/adr/0004-license.md)
- [ADR-0005: deterministic demo data](docs/adr/0005-demo-data.md)
- [ADR-0006: license rationale](docs/adr/0006-license-rationale.md)
- [ADR-0007: WebSocket transport](docs/adr/0007-websocket-transport.md)
- [ADR-0008: ARQ vs Celery](docs/adr/0008-arq-vs-celery.md)
- [ADR-0009: Monaco editor and white-label theme](docs/adr/0009-monaco-editor-and-theme-storage.md)
