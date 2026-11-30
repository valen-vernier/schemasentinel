# Rules catalog

SchemaSentinel emits one unified `Finding` per rule hit. Every rule implements the `Analyzer` protocol and is registered with `@register_analyzer`. This catalog is the developer-facing contract for rule IDs, categories, severities, engines, evidence and recommendations.

Conventions:

- Severity values: `critical`, `high`, `medium`, `low`.
- Engine values: `postgres`, `mysql`, `both`.
- Category values match `Analyzer.category` and drive category scoring.
- "SQL sugerido" is advisory text rendered in the UI and reports. SchemaSentinel never executes it and never exposes an execution path.
- Evidence stores counts, patterns and masked examples only. Raw sampled values are never written to metadata, logs or reports.
- User-facing titles, descriptions and recommendations are Spanish (es-AR) strings in the analyzer modules; the descriptions below are developer-facing English summaries.

## Scoring and availability

- Category caps sum to 100: `design=20`, `indexes=20`, `data_quality=15`, `pii=15`, `performance=15`, `maintenance=15`.
- Health bands are `85-100` healthy, `70-84` moderate, `50-69` weak, `30-49` heavily problematic and `<30` critical.
- `PERF001` and `PERF002` are skipped, not reported as clean, when query-digest evidence is unavailable. Each skipped rule is persisted in `scan_analyzer_status` with `rule_id`, `category`, `analyzer`, `status='not_analyzed'` and a machine-readable `reason`, and appears as "No analizado" in the UI and reports.
- Query digest rules exclude connector introspection queries; clean demos must emit zero `performance` findings and score at least `95`.
- Maintenance rules apply only when size, dead-row, vacuum or statistics thresholds are met. Small clean demo tables intentionally emit no `MNT` findings.
- The clean demo databases are seeded to remain inside the healthy band; the flawed demo databases are seeded to exercise the cataloged IDs and demonstrate calibrated penalties.

## Índices (IDX)

| ID | Categoría | Gravedad | Motores | Qué detecta | Evidencia | Recomendación | SQL sugerido |
| --- | --- | --- | --- | --- | --- | --- | --- |
| IDX001 | indexes | high | both | Foreign key columns without a supporting index whose leading column matches the referenced key. | Constraint name, qualified child table and column, index metadata, estimated row count. | Add a supporting index so parent deletes, updates and joins do not scan the child table. | Advisory `CREATE INDEX` on the FK column; reviewed and applied by the database owner. |
| IDX002 | indexes | medium | both | Duplicate or prefix-overlapping indexes with the same leading columns. | Index definitions, key order, uniqueness flags, size estimates. | Keep the most selective or widest useful index and preserve uniqueness constraints. | Advisory `DROP INDEX CONCURRENTLY` candidate after workload validation; never auto-executed. |
| IDX003 | indexes | medium | both | Indexes with near-zero scans over the retention window despite ongoing writes. | Usage counters such as `idx_scan`, last observed activity, write-cost estimate. `ScanContext.index_usage` is not populated by API scans in v1.0.0, so this rule cannot fire there. | Confirm there are no seasonal or reporting queries, then remove the unused index. | Advisory drop statement with a review note; no automatic deletion. |
| IDX004 | indexes | high | both | High sequential-scan ratio on large tables with selective filters or joins. | Table row estimate and sequential versus index scan ratio from table statistics; digest predicates are not used in v1.0.0. | Add an index supporting the dominant filter or consider range partitioning. Deriving composite column lists from normalized predicates is future work. | Advisory single-column `CREATE INDEX` placeholder; not executed and not derived from predicates. |
| IDX005 | indexes | high | both | Tables without a primary key or equivalent not-null unique key. | Qualified table name, constraint metadata, nullable unique candidates. | Define a stable primary key; use a surrogate key when no natural key is reliable. | Advisory `ALTER TABLE ... ADD PRIMARY KEY` after duplicate and null cleanup. |

## Diseño y normalización (DSN)

| ID | Categoría | Gravedad | Motores | Qué detecta | Evidencia | Recomendación | SQL sugerido |
| --- | --- | --- | --- | --- | --- | --- | --- |
| DSN001 | design | medium | both | Text or varchar columns storing comma or semicolon delimited lists of values. | Masked delimiter patterns, ratio of rows with multiple tokens, column name. | Normalize repeated values into a child table or document a JSON access contract. | Advisory child-table and backfill skeleton; never executed. |
| DSN002 | design | medium | both | Numbered or parallel column groups such as `phone1`, `phone2` or `address_1`. | Column-name clusters, null ratio per column, group size. | Replace the group with a child table containing an ordinal or type column. | Advisory `INSERT INTO child ... SELECT` backfill template; not executed. |
| DSN003 | design | high | both | Date or timestamp values stored in character columns. | Regex match rate, masked format patterns, lexical minimum and maximum. | Migrate to `DATE` or `TIMESTAMP` with an explicit timezone policy. | Advisory `ALTER TABLE ... TYPE DATE USING ...` template; not executed. |
| DSN004 | design | high | both | Monetary values stored in `FLOAT`, `DOUBLE` or `REAL`. | Column type, scale patterns, rounding-error examples from synthetic values. | Use `NUMERIC` or `DECIMAL` with fixed scale and store currency in a separate column. | Advisory `ALTER TABLE ... TYPE NUMERIC(p,s)` template; not executed. |
| DSN005 | design | low | both | Nullable columns that are always populated across a large sample with no optional semantics documented. | Null ratio of zero, sampled row count, declared nullability. | Consider `NOT NULL` after confirming the ingest contract, or document intentional optionality. | Advisory `SET NOT NULL` after validation; not executed. |
| DSN006 | design | low | both | Mixed identifier conventions, plural and singular mixes, abbreviations or reserved words. | Violating identifiers, detected convention, rule version. | Adopt one naming convention and rename gradually through compatibility views. | Advisory rename or view template; not executed. |
| DSN007 | design | medium | both | Tables with no primary or foreign key relationships in an otherwise connected schema. | Schema graph degree, row estimate, qualified table name. | Confirm whether the table is a standalone lookup; add relationships if it belongs to the domain model. | Advisory `ADD CONSTRAINT ... FOREIGN KEY` after cleanup; not executed. |
| DSN008 | design | medium | both | Wide tables above the column-count threshold with many mostly-null columns. | Column count, per-column null ratios, average row-size estimate. | Split into a core table plus optional or vertical tables. | Advisory view and table-split template; not executed. |
| DSN009 | design | low | both | Mutable business tables without `created_at` and `updated_at` audit timestamps. | Column list, catalog hints for last modification, table size. | Add audit timestamps with defaults and a controlled update mechanism. | Advisory `ADD COLUMN ... DEFAULT now()` plus update trigger; not executed. |

## Calidad de datos (DQ)

| ID | Categoría | Gravedad | Motores | Qué detecta | Evidencia | Recomendación | SQL sugerido |
| --- | --- | --- | --- | --- | --- | --- | --- |
| DQ001 | data_quality | medium | both | Configured columns whose null ratio exceeds the allowed threshold. | Null count, total count, threshold, sampling window. | Fix ingest validation or document the column as intentionally optional. | Advisory backfill or null-conversion template; not executed. |
| DQ002 | data_quality | high | both | Duplicate values in a configured candidate key. | Duplicate group count, masked key pattern, configured key columns. | Deduplicate records, then enforce uniqueness with a constraint. | Advisory dedupe and `ADD CONSTRAINT UNIQUE` template; not executed. |
| DQ003 | data_quality | high | both | Child rows referencing missing parents when a foreign key is absent or disabled. | Orphan count, child and parent object refs, masked key patterns. | Repair or archive orphan rows, then enforce the relationship. | Advisory cleanup plus `ADD CONSTRAINT FOREIGN KEY` template; not executed. |
| DQ004 | data_quality | high | both | Numeric or date values outside configured minimum and maximum bounds. | Threshold, violation count, bounded quantiles, rule version. | Reject or clamp invalid input at ingest and add a check constraint. | Advisory `ADD CONSTRAINT CHECK` after cleanup; not executed. |
| DQ005 | data_quality | medium | both | Values failing the configured email syntax heuristic. | Invalid count, masked pattern, detector version. | Validate email syntax at input and quarantine invalid rows for review. | Advisory review and correction template keyed by primary key; not executed. |
| DQ006 | data_quality | medium | both | Argentine CUIT or CUIL values with invalid format or check digit. | Masked pattern, invalid count, checksum algorithm version. | Validate against the official algorithm at ingest and confirm typo corrections with the data owner. | Advisory correction template keyed by primary key; not executed. |
| DQ007 | data_quality | medium | both | DNI values failing configured length or format checks. | Masked pattern, invalid count, locale setting. | Normalize formatting and validate length without guessing missing digits. | Advisory normalization `UPDATE` template; not executed. |
| DQ008 | data_quality | medium | both | Phone values failing configured E.164 or local format rules. | Masked pattern, invalid count, locale configuration. | Store E.164 plus display formatting and validate country codes at ingest. | Advisory normalization `UPDATE` template; not executed. |
| DQ009 | data_quality | low | both | Statistical outliers detected with IQR or z-score thresholds. | Method, thresholds, outlier count, bounded quantiles. | Review business context before acting; do not delete outliers automatically. | Advisory filtered view for review; not executed. |
| DQ010 | data_quality | low | both | Columns with very few distinct values relative to row count. | Distinct count, distinct ratio, masked value patterns. | Consider a lookup table or enum, or confirm the flag semantics. | Advisory lookup-table creation template; not executed. |
| DQ011 | data_quality | low | both | Near-unique values in columns expected to be categorical. | Distinct ratio, masked patterns, row count. | Check for free-text leakage into categorical fields and normalize where possible. | Advisory grouping view for rare values; not executed. |

## PII y privacidad (PII)

| ID | Categoría | Gravedad | Motores | Qué detecta | Evidencia | Recomendación | SQL sugerido |
| --- | --- | --- | --- | --- | --- | --- | --- |
| PII001 | pii | high | both | Columns with high email regex match rate plus name or comment heuristics. | Masked pattern, match ratio, heuristic signals, detector version. | Classify as PII, restrict access and mask values outside the production store. | Advisory masked view or column policy template; not executed. |
| PII002 | pii | medium | both | Phone-like columns detected through regex and naming heuristics. | Masked pattern, match ratio, locale setting. | Classify as PII, mask in reports and restrict exports. | Advisory masked view template; not executed. |
| PII003 | pii | high | both | DNI-shaped identifiers detected by pattern and column-name heuristics. | Masked pattern, match ratio, detector version. | Treat as a sensitive identifier, exclude from logs and mask all evidence. | Advisory masked view or tokenization-column template; not executed. |
| PII004 | pii | high | both | CUIT or CUIL shaped identifiers detected by pattern and naming heuristics. | Masked pattern, match ratio, checksum validity ratio. | Classify as sensitive, restrict access and retain only while legally required. | Advisory masked view template; not executed. |
| PII005 | pii | critical | both | 13 to 19 digit values passing Luhn checks and matching card-prefix patterns. | Masked pattern, match ratio, BIN prefix pattern only, never the full number. | Never store the full card number; tokenize through the payment processor and purge existing values. | Advisory purge or token-migration template; not executed. |
| PII006 | pii | medium | both | Evidence renderers configured to show unmasked examples or sample rows above the cap. | Rule configuration, renderer setting, configured sample row limit. | Enforce the masking function and row cap in every analyzer and report renderer. | None; configuration and policy change only. |

## Rendimiento (PERF)

| ID | Categoría | Gravedad | Motores | Qué detecta | Evidencia | Recomendación | SQL sugerido |
| --- | --- | --- | --- | --- | --- | --- | --- |
| PERF001 | performance | medium | both | Slow statements above the configured duration threshold in engine digest views. | Normalized fingerprint, p95 duration, call count, digest source. | Inspect the top fingerprints first and add indexes or rewrite the statement. | Advisory index or rewrite template; not executed. |
| PERF002 | performance | low | both | The same logical query running repeatedly with many literal variants after normalization. | sqlglot fingerprint hash, literal-stripped template and digest call count as the normalized executions proxy. | Parameterize queries and reuse prepared statements. | None; application change, with optional prepared-statement examples. |
| PERF003 | performance | high | both | Sequential scan nodes on large estimated row counts in `EXPLAIN` plans. | Plan-node excerpt, estimated rows, filter predicate, qualified table name. | Add an index supporting the predicate or adjust the query to use an existing key. | Advisory `CREATE INDEX` matching the plan predicate; not executed. |
| PERF004 | performance | medium | both | Large or disk-backed sort nodes with high cost in query plans. | Sort node, sort keys, estimated rows, temporary or disk usage marker. | Add an index matching the `ORDER BY` prefix or use keyset pagination. Deriving the column list from plan keys is future work. | Advisory single-column `CREATE INDEX` placeholder; not executed. |
| PERF005 | performance | high | both | Nested-loop joins over large outer and inner row estimates without a selective lookup index. | Join node, outer and inner estimates, available inner indexes. | Add an inner lookup index, rewrite the join or refresh stale statistics. | Advisory index and `ANALYZE` suggestion; not executed. |

## Mantenimiento (MNT)

| ID | Categoría | Gravedad | Motores | Qué detecta | Evidencia | Recomendación | SQL sugerido |
| --- | --- | --- | --- | --- | --- | --- | --- |
| MNT001 | maintenance | medium | both | Estimated dead or reclaimable space above the configured ratio. | Table size, dead-row estimate, bloat method, qualified table name. | Schedule `VACUUM FULL` or `pg_repack` on PostgreSQL, or `OPTIMIZE TABLE` on MySQL, during a maintenance window. | Advisory maintenance command for the DBA; never executed by the connector. |
| MNT002 | maintenance | medium | postgres | High dead-tuple ratio reported by PostgreSQL statistics. | `n_live_tup`, `n_dead_tup`, ratio, qualified table name. | Tune autovacuum or run a targeted vacuum after checking workload impact. | Advisory `VACUUM (ANALYZE)` suggestion; not executed. |
| MNT003 | maintenance | high | postgres | Large tables with no recorded vacuum or autovacuum run. | `last_vacuum`, `last_autovacuum`, dead-tuple count, table size. | Enable autovacuum or schedule vacuuming and investigate disabled per-table settings. | Advisory `VACUUM (ANALYZE)` suggestion; not executed. |
| MNT004 | maintenance | medium | both | Stale or absent optimizer statistics after large data changes. | `last_analyze`, `last_autoanalyze` or MySQL stats timestamp, row-count drift. | Run `ANALYZE` during a maintenance window and adjust automatic statistics settings. | Advisory `ANALYZE` or `ANALYZE TABLE` command; not executed. |

## Not emitted

`SEC001`–`SEC003` privilege and secret-material checks are documented as future work. Connectors currently reject write-capable target roles during read-only verification, but no security findings are emitted by the analyzer registry.
