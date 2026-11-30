# SchemaSentinel

## Español

![backend CI](https://github.com/valen-vernier/schemasentinel/actions/workflows/ci.yml/badge.svg?branch=master&job=backend)
![integration CI](https://github.com/valen-vernier/schemasentinel/actions/workflows/ci.yml/badge.svg?branch=master&job=integration)
![coverage CI](https://github.com/valen-vernier/schemasentinel/actions/workflows/ci.yml/badge.svg?branch=master&job=coverage)
![frontend CI](https://github.com/valen-vernier/schemasentinel/actions/workflows/ci.yml/badge.svg?branch=master&job=frontend)
![docker CI](https://github.com/valen-vernier/schemasentinel/actions/workflows/ci.yml/badge.svg?branch=master&job=docker)
![smoke CI](https://github.com/valen-vernier/schemasentinel/actions/workflows/ci.yml/badge.svg?branch=master&job=smoke)
![secrets CI](https://github.com/valen-vernier/schemasentinel/actions/workflows/ci.yml/badge.svg?branch=master&job=secrets)
![combined coverage](https://img.shields.io/badge/combined%20coverage-84.24%25-brightgreen)
![license MIT](https://img.shields.io/badge/license-MIT-blue)

**Auditorías de salud, calidad y gobernanza de bases de datos que se pueden explicar al cliente.**

SchemaSentinel se conecta en **solo lectura** a PostgreSQL o MySQL, ejecuta reglas verificables y convierte cada hallazgo en un informe en español (es-AR) con severidad, evidencia enmascarada y SQL sugerido. El SQL **nunca se ejecuta automáticamente**.

Está pensado para PyMEs sin DBA dedicado, agencias de desarrollo, consultores y startups que necesitan repetir una auditoría antes de producción, en una revisión trimestral o en una due diligence. Reemplaza los scripts SQL ad hoc por un proceso reproducible: se puede mostrar qué está mal, por qué importa y qué debería revisar el dueño de la base.

### Antes / después (bases de demostración sintéticas)

| Motor | Base con defectos | Base limpia | Hallazgos (con defectos → limpia) |
| --- | ---: | ---: | --- |
| PostgreSQL | 23.40 | 100.00 | 104 → 0 |
| MySQL | 35.65 | 100.00 | 80 → 0 |

Cifras, desglose por categoría y método de obtención: [PROJECT_FACTS.md](docs/PROJECT_FACTS.md). Informes reales generados por CI: [docs/samples](docs/samples/README.md).

### Inicio rápido (verificado contra el job `smoke` de CI)

```bash
git clone https://github.com/valen-vernier/schemasentinel.git
cd schemasentinel
cp .env.example .env
# Reemplazá JWT_SECRET y SENTINEL_FERNET_KEYS; en local Compose tiene valores dev-only.
docker compose up --build -d --wait --wait-timeout 300
```

El job `smoke` de CI usa exactamente ese `docker compose up --build -d --wait --wait-timeout 300` y luego ejecuta `scripts/smoke.py`.

- API: `http://localhost:8000` · UI: `http://localhost:5173`
- No hay usuarios sembrados. Creá el primero con `POST /api/v1/auth/register` y luego iniciá sesión en la UI.
- En Conexiones → Nueva conexión usá el rol de solo lectura `demo_ro` (contraseña local de demo `demo_ro`):

| Variante | Host:puerto | Base | Motor |
| --- | --- | --- | --- |
| Con defectos | `demo-postgres:5432` | `demo` | PostgreSQL |
| Limpia | `demo-postgres-clean:5432` | `demo_clean` | PostgreSQL |
| Con defectos | `demo-mysql:3306` | `demo` | MySQL |
| Limpia | `demo-mysql-clean:3306` | `demo_clean` | MySQL |

Luego presioná **Escanear** y abrí el detalle del scan. Para reproducir los 11 hallazgos de calidad de datos, importá el YAML de reglas que usa `scripts/smoke.py` en `import_demo_quality_rules`. El script completo de verificación es:

```bash
python scripts/smoke.py --no-start --artifacts-dir artifacts/smoke-reports --summary-json artifacts/smoke-summary.json --timeout 300
```

### CLI

```bash
cd backend
.venv/Scripts/python -m app.cli scan --dsn 'postgresql://demo_ro:demo_ro@127.0.0.1:5432/demo' --engine postgres --format pdf --out report.pdf
.venv/Scripts/python -m app.cli scan --dsn 'mysql://demo_ro:demo_ro@127.0.0.1:3306/demo_clean' --engine mysql --format html --out clean.html
```

En POSIX usá `.venv/bin/python`. Con el paquete instalado también existe `sentinel scan --dsn ... --engine postgres --format xlsx --out report.xlsx`. Los DSN reales no se imprimen; nunca pongas contraseñas de producción en ejemplos ni en logs.

### Cómo funcionan las reglas

Cada regla es un `Analyzer` registrado con `@register_analyzer`. El registry filtra por motor, la regla recibe un `ScanContext` de solo lectura (snapshot, estadísticas y contadores muestreados) y devuelve `FindingDraft`. Esos hallazgos alimentan el scoring por categoría, la UI, el diff y los informes HTML/PDF/XLSX. Hay **40 IDs de regla catalogados y 36 plugins registrados**; el detalle por categoría y motor está en [PROJECT_FACTS.md](docs/PROJECT_FACTS.md).

Las reglas de calidad de datos son declarativas (YAML) y los umbrales se pueden activar, desactivar o sobrescribir por organización. La evidencia guarda conteos, patrones y ejemplos enmascarados; nunca filas crudas de PII. Cuando una regla de rendimiento no puede ejecutarse por permisos o extensión faltante, se registra como `not_analyzed`, no como "sin problemas".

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

Las etapas del scan son `connecting → introspecting → analyzing:<rule_id> → scoring → reporting → done`. Más detalle en [ARCHITECTURE.md](docs/ARCHITECTURE.md).

### Demo (GIF pendiente)

> Placeholder: `docs/assets/demo.gif` — recorrido de 45–60 s. Guion en [DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md).

### Informes de ejemplo

- [PostgreSQL con defectos (HTML)](docs/samples/postgres_flawed_report.html) · [PDF](docs/samples/postgres_flawed_report.pdf) · [XLSX](docs/samples/postgres_flawed_report.xlsx)
- [MySQL con defectos (HTML)](docs/samples/mysql_flawed_report.html) · [PDF](docs/samples/mysql_flawed_report.pdf) · [XLSX](docs/samples/mysql_flawed_report.xlsx)
- [PostgreSQL limpio (PDF)](docs/samples/postgres_clean_report.pdf) · [MySQL limpio (PDF)](docs/samples/mysql_clean_report.pdf)

Son archivos reales generados por CI desde datos sintéticos, no maquetas con números inventados.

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

### Seguridad, resumen

- Rol `sentinel_ro` de solo lectura en la base destino; el conector rechaza roles con privilegios de escritura.
- Transacciones de solo lectura, timeouts y límites de filas; validación de host/IP contra listas de allow/deny (SSRF).
- Credenciales cifradas con Fernet y envelopes versionados (`SENTINEL_FERNET_KEYS`), con rotación documentada.
- Evidencia de PII enmascarada y SQL sugerido renderizado como texto inerte: no hay ruta de ejecución.

Detalle completo, scripts de permisos y rotación: [SECURITY.md](docs/SECURITY.md).

### Limitaciones conocidas

- Sólo PostgreSQL y MySQL; no hay conectores para otros motores.
- PERF001/PERF002 requieren `pg_stat_statements` (PostgreSQL) o `performance_schema` con el consumidor `statements_digest` (MySQL) y permisos específicos. Sin eso se marcan `not_analyzed`.
- `IDX003` consume contadores de uso de índices que hoy no se poblarán en los scans de la API; no dispara en ese flujo.
- `SEC001`–`SEC003` están documentadas como trabajo futuro: no se emiten hallazgos de seguridad.
- La CLI implementa sólo `scan`; el diff de esquemas existe en la API, no como subcomando CLI.
- `white_label` se persiste pero el theming por organización aún no se renderiza; la UI tiene tema claro/oscuro local.
- Los planes `EXPLAIN` los sintetiza el propio scanner (`SELECT * ... ORDER BY 1`, máximo 10); no se aceptan planes proporcionados por el usuario.
- MNT002/MNT003 son específicas de PostgreSQL; las estadísticas de mantenimiento de MySQL son menos granulares.
- El PDF usa WeasyPrint y tiene un fallback mínimo si faltan librerías Pango; ese fallback limita la cantidad de hallazgos incluidos.
- El GIF de demo y la landing page pública todavía no están publicados; ver [PROJECT_FACTS.md](docs/PROJECT_FACTS.md).

### Pruebas y verificación

```bash
make backend-test               # 158 tests por omisión (146 unit + 12 API SQLite)
make backend-test-integration   # 8 tests Docker/testcontainers
make coverage-report            # unit.json e integration.json separados
make frontend-check             # ESLint, TypeScript, Vitest (4 tests) y build
make secret-scan                # historial Git completo
python scripts/smoke.py         # extremo a extremo; también acepta --no-start
```

La combinación de cobertura es 84.24% según el artefacto `combined-coverage-xml` del CI. Ver [PROJECT_FACTS.md](docs/PROJECT_FACTS.md) para comandos, artefactos y cifras exactas. La matriz positiva/negativa de cada regla está en [RULES_TEST_MATRIX.md](docs/RULES_TEST_MATRIX.md).

### Documentación

- [Datos verificados del proyecto](docs/PROJECT_FACTS.md)
- [Arquitectura](docs/ARCHITECTURE.md)
- [Catálogo de reglas](docs/RULES_CATALOG.md)
- [Matriz de pruebas de reglas](docs/RULES_TEST_MATRIX.md)
- [Seguridad](docs/SECURITY.md)
- [Guion de demo](docs/DEMO_SCRIPT.md)
- [Comercial](docs/COMMERCIAL.md) · [Propuesta](docs/commercial/PROPUESTA_PLANTILLA.md) · [One-pager](docs/commercial/ONE_PAGER.md) · [Posts LinkedIn (borradores)](docs/commercial/PITCH_LINKEDIN.md)
- [CV entry](docs/CV_ENTRY.md)
- [Changelog](CHANGELOG.md) · [Notas de versión](docs/RELEASE_NOTES.md) · [Release v1.0.0](docs/RELEASE_v1.0.0.md)
- ADRs: [0001](docs/adr/0001-partition-findings.md), [0002](docs/adr/0002-fernet-envelope.md), [0003](docs/adr/0003-declarative-quality-rules.md), [0004](docs/adr/0004-license.md), [0005](docs/adr/0005-demo-data.md), [0006](docs/adr/0006-license-rationale.md), [0007](docs/adr/0007-websocket-transport.md), [0008](docs/adr/0008-arq-vs-celery.md), [0009](docs/adr/0009-monaco-editor-and-theme-storage.md), [0010](docs/adr/0010-scoring-calibration.md)

## English

SchemaSentinel audits PostgreSQL and MySQL health, data quality and governance through **read-only** connections. It turns each finding into a Spanish (es-AR) report with severity, masked evidence and advisory SQL that is **never executed automatically**.

It is aimed at SMEs without a dedicated DBA, agencies, consultants and startups preparing for production reviews or due diligence. Verified demo results: PostgreSQL 23.40 flawed → 100.00 clean (104 → 0 findings); MySQL 35.65 → 100.00 (80 → 0). Every number, command and source is in [PROJECT_FACTS.md](docs/PROJECT_FACTS.md).

### Quick start (matches the CI `smoke` job)

```bash
git clone https://github.com/valen-vernier/schemasentinel.git
cd schemasentinel
cp .env.example .env
# set JWT_SECRET and SENTINEL_FERNET_KEYS; Compose has dev-only defaults for local use
docker compose up --build -d --wait --wait-timeout 300
```

API at `http://localhost:8000`, UI at `http://localhost:5173`. No users are seeded: create one with `POST /api/v1/auth/register`, then sign in. Add a connection using the local `demo_ro` role against `demo-postgres:5432/demo` (flawed) or `demo-postgres-clean:5432/demo_clean` (clean); MySQL equivalents are `demo-mysql` and `demo-mysql-clean`. Launch a scan and open the detail view.

### CLI

```bash
cd backend
.venv/bin/python -m app.cli scan --dsn 'postgresql://demo_ro:demo_ro@127.0.0.1:5432/demo' --engine postgres --format pdf --out report.pdf
```

The installed entry point is `sentinel scan --dsn ... --engine postgres --format xlsx --out report.xlsx`. Real DSNs are not printed.

### Rules, security and limits

Each rule is an `Analyzer` registered with `@register_analyzer`; there are 40 cataloged rule IDs and 36 registered plugins. Data-quality rules are declarative YAML; evidence is masked and missing digest evidence is reported as `not_analyzed`. Credentials use versioned Fernet envelopes, target hosts are validated against allow/deny lists, and suggested SQL is inert text.

Known limits: PostgreSQL and MySQL only; digest rules need `pg_stat_statements`/`performance_schema` grants; `IDX003` has no populated index-usage input in API scans; `SEC001`–`SEC003` are future work; the CLI only has `scan`; organization white-label rendering is future work; EXPLAIN plans are synthesized by the scanner; PDF has a minimal fallback; the demo GIF and landing page are not published yet.

### Verification

CI runs 7 jobs (backend, integration, coverage, frontend, docker, smoke, secrets) and publishes coverage XML plus real PDF/HTML/XLSX reports. Locally: `make backend-test` (158 tests), `make backend-test-integration` (8 Docker tests), `make frontend-check` (4 Vitest tests). Combined coverage is 84.24%. See [PROJECT_FACTS.md](docs/PROJECT_FACTS.md) and [sample reports](docs/samples/README.md).

### Documentation

[Project facts](docs/PROJECT_FACTS.md) · [Architecture](docs/ARCHITECTURE.md) · [Rules catalog](docs/RULES_CATALOG.md) · [Rules test matrix](docs/RULES_TEST_MATRIX.md) · [Security](docs/SECURITY.md) · [Demo script](docs/DEMO_SCRIPT.md) · [Commercial](docs/COMMERCIAL.md) · [CV entry](docs/CV_ENTRY.md) · [Changelog](CHANGELOG.md) · [Release notes](docs/RELEASE_v1.0.0.md)
