# CV entry

Todas las cifras usan como fuente [PROJECT_FACTS.md](PROJECT_FACTS.md).

## Español

**SchemaSentinel — Auditoría de salud, calidad y gobernanza de bases de datos (Python/FastAPI · React/TypeScript)**  
Plataforma de auditoría en solo lectura para PostgreSQL y MySQL que genera informes en español con score, hallazgos priorizados y SQL sugerido nunca ejecutado.

- Implementé **40 IDs de regla** catalogados (**36 plugins registrados**) en seis categorías, con registry por motor, evidencia enmascarada y exportación HTML/PDF/XLSX.
- Validé el producto con **7 jobs de CI**, **158 tests backend por omisión**, **8 tests de integración Docker**, **4 tests frontend** y **84.24% de cobertura combinada**.
- Calibré la demo sintética con escaneos repetibles: PostgreSQL **23.40 → 100.00** y MySQL **35.65 → 100.00**, con **104 → 0** y **80 → 0** hallazgos respectivamente.

## English

**SchemaSentinel — Database health, quality and governance audits (Python/FastAPI · React/TypeScript)**  
Read-only auditing platform for PostgreSQL and MySQL that produces Spanish reports with a health score, prioritized findings and advisory SQL that is never auto-executed.

- Built 40 cataloged rule IDs (36 registered analyzer plugins) across six categories, with engine filtering, masked evidence and HTML/PDF/XLSX reports.
- Verified with 7 CI jobs, 158 default backend tests, 8 Docker integration tests, 4 frontend tests and 84.24% combined coverage.
- Calibrated a synthetic demo: PostgreSQL 23.40 → 100.00 and MySQL 35.65 → 100.00, with 104 → 0 and 80 → 0 findings.

## Posibles preguntas de entrevista

### 1. ¿Cómo se usa `pg_stat_statements` y qué pasa si no está disponible?

`PostgresConnector.get_query_stats` consulta `pg_stat_statements` (`calls`, `total_exec_time`, `mean_exec_time`), filtra `SELECT` del usuario actual, excluye vistas del sistema, ordena por tiempo total y limita a 100 filas en `backend/app/connectors/postgres.py:334-368`. Las huellas se recalculan con `sql_guard.fingerprint` en `backend/app/services/sql_guard.py:35-45`. Sólo PERF001 y PERF002 consumen esos datos (`backend/app/analyzers/performance.py:14-110`). Si la consulta falla, `query_stats_available=False` y `AnalyzerService` marca ambos como `not_analyzed` con motivo (`backend/app/services/analyzer_service.py:31-48`), no como hallazgos limpios. MySQL usa `events_statements_summary_by_digest` en `backend/app/connectors/mysql.py:303-348`.

### 2. ¿Por qué índices compuestos y dónde se usan realmente?

Hay que distinguir dos cosas. La metadata DB sí tiene índices compuestos deliberados —por ejemplo `ix_findings_scan_severity` y el índice de `mv_score_trends`— para las consultas dominantes por `scan_id`, severidad y tendencia (`docs/adr/0001-partition-findings.md:11-15`, `backend/alembic/versions/20261129a001_initial.py:114`). En los informes, en cambio, las sugerencias de IDX004/PERF003/PERF004 hoy son texto advisory con marcadores de una sola columna (`backend/app/analyzers/indexes.py:141-183`, `backend/app/analyzers/performance.py:122-180`): el generador no extrae columnas de predicados normalizados. Derivar índices compuestos reales a partir de digests/EXPLAIN es trabajo futuro; no hay que presentarlo como implementado.

### 3. ¿Cómo funciona la rotación de claves Fernet?

`SENTINEL_FERNET_KEYS` se parsea como pares `kid:clave` ordenados en `backend/app/core/config.py:31-34,71-82`. `KeyRing` cifra con el primer par activo y guarda `{"v":1,"kid":...,"data":...}`; al descifrar intenta primero el `kid` embebido y luego todas las claves configuradas (`backend/app/core/crypto.py:12-56`). Las credenciales se cifran al crear/actualizar una conexión y se descifran al conectar (`backend/app/services/connection_service.py:39-76`). El procedimiento de rotación está en `docs/SECURITY.md:69-84`, pero el job de rewrap mencionado ahí **no está implementado**: hoy se reenvuelve al reescribir la fila; la prueba simula el flujo en `backend/tests/unit/test_security_hardening.py:279-299`.

### 4. ¿Cómo se calibró el score?

`backend/app/services/scoring.py:3-89` define topes por categoría (design 20, indexes 20, data_quality 15, pii 15, performance 15, maintenance 15 = 100), pesos por severidad (critical 4, high 3, medium 2, low 1), factor de repetición por regla y saturación en 25 puntos: `penalty = cap * min(1, weighted/25)`. Cada categoría se redondea a dos decimales y el score global es la suma. Las bandas de salud (85–100, 70–84, 50–69, 30–49, <30) son política documentada en `docs/adr/0010-scoring-calibration.md:33-36`, no una clase separada en código. Los umbrales del smoke (`[20,90]` y `>=95`) están en `scripts/smoke.py:34-35`.

### 5. ¿Cómo se garantiza que sea realmente de solo lectura?

En PostgreSQL se aplica `SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY` con `statement_timeout` e `idle_in_transaction_session_timeout` y se verifica que el rol no sea superuser/createdb/createrole y que `transaction_read_only` esté activo (`backend/app/connectors/postgres.py:41-59,93-119`). En MySQL se usa `SET SESSION TRANSACTION READ ONLY`, `MAX_EXECUTION_TIME` y validación de `SHOW GRANTS` (`backend/app/connectors/mysql.py:39-57,86-102`). Antes de conectar se resuelve el host y se aplican listas allow/deny contra SSRF (`backend/app/core/net.py:22-47`, `backend/app/services/introspection_service.py:54-69`). El muestreo tiene un límite duro de filas y el SQL sugerido se renderiza como texto inerte: no hay ruta de ejecución.
