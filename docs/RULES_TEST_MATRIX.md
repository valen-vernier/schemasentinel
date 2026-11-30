# Rules test matrix

`backend/tests/unit/test_rule_matrix.py` is the single parametrized audit for every rule ID in `docs/RULES_CATALOG.md`: IDX001-005, DSN001-009, DQ001-011, PII001-006, PERF001-005 and MNT001-004. Each rule has one positive case (the exact ID is emitted) and one negative case (the same analyzer or validator path runs on a clean scenario and the exact ID is absent). DQ006-008 and DQ011 are emitted by validators, so their cases call `validate_rule` directly; the other DQ cases run through the registered analyzer, which delegates to the same validator. All other cases call the registered analyzer from `get_analyzers`.

Test parameter IDs follow the pattern `<rule-id>-positive` and `<rule-id>-negative` (for example `IDX001-positive` and `IDX001-negative`). The `test_matrix_covers_rules_catalog` case guards against a missing or duplicated rule ID.

| Rule ID | Positive test | Negative test | Demo-DB trigger |
| --- | --- | --- | --- |
| IDX001 | `IDX001-positive` — FK without a leading-column index | `IDX001-negative` — FK covered by an index | PostgreSQL `order_items.order_id` (`fk_order_items_order`); also `invoices.order_id`, `cart_items.cart_id`, `categories.parent_category_id`, `reviews.customer_id`. InnoDB auto-indexes declared MySQL FKs, so IDX001 is not expected there. |
| IDX002 | `IDX002-positive` — indexes sharing a leading column | `IDX002-negative` — indexes with different leading columns | `customers(email)` + `customers(email, created_at)`; also `products(name)` + `products(name, category_id)` and `orders(customer_id)` + `orders(customer_id, status_txt)`. |
| IDX003 | `IDX003-positive` — index with zero recorded scans | `IDX003-negative` — index above the scan threshold | Not demonstrated by demo seed — requires `index_usage` counters at or below `max_scans` for an existing index such as `public.products.idx_products_name`. |
| IDX004 | `IDX004-positive` — high sequential-scan ratio on a large table | `IDX004-negative` — index scans dominate | Not demonstrated by demo seed — requires `TableStats.seq_scan` and `idx_scan` activity on `public.orders` with `seq_scan_ratio` at least 0.8 and at least 10,000 rows. |
| IDX005 | `IDX005-positive` — table with no key | `IDX005-negative` — table with a primary key | `audit_events` and `legacy_notes_dump` have no primary key. |
| DSN001 | `DSN001-positive` — delimited list pattern | `DSN001-negative` — plain text column | `products.tags` stores CSV values such as `electronics,featured` and `home,clearance,sale`. |
| DSN002 | `DSN002-positive` — numbered column group | `DSN002-negative` — no numbered group | `customers.phone1`, `phone2` and `phone3`. |
| DSN003 | `DSN003-positive` — date pattern in a VARCHAR column | `DSN003-negative` — text without date values | `employees.hire_date_text`, `customers.birth_date_text`, `orders.order_date_text` and `legacy_notes_dump.imported_at`. |
| DSN004 | `DSN004-positive` — money column with an approximate type | `DSN004-negative` — decimal money column | `products.cost_double`, `products.list_price_double` and `payments.amount_float`. |
| DSN005 | `DSN005-positive` — nullable column with no nulls in a large sample | `DSN005-negative` — sampled null present | `customers.middle_name` and `products.short_description` are nullable but populated in every row. |
| DSN006 | `DSN006-positive` — camelCase and snake_case identifiers | `DSN006-negative` — snake_case only | Not demonstrated by demo seed — requires camelCase identifiers starting with a lowercase letter (for example `loginName`) alongside snake_case; the seeded `"UsrAccount"` columns are PascalCase (`"LoginName"`, `"CreatedAt"`) and do not match the camelCase detector. |
| DSN007 | `DSN007-positive` — table with no key or relationships | `DSN007-negative` — table with a primary key | `legacy_notes_dump` has no key or relationships; `audit_events` is also isolated. |
| DSN008 | `DSN008-positive` — wide table with mostly nullable columns | `DSN008-negative` — wide table with required columns | Not demonstrated by demo seed — requires at least 20 columns with at least half nullable; `products` has 38 columns but only 2 are nullable. |
| DSN009 | `DSN009-positive` — large table without audit timestamps | `DSN009-negative` — audit timestamps present | `inventory` (8,000 rows) has no `created_at`/`updated_at`; `settings` and `legacy_notes_dump` lack them too, and `"UsrAccount"` uses PascalCase timestamps only. |
| DQ001 | `DQ001-positive` — observed null ratio above threshold | `DQ001-negative` — observed ratio at or below threshold | `products.sale_price` is NULL every 17th row; requires a configured `null_ratio` rule with `max_null_ratio` below the observed ratio. |
| DQ002 | `DQ002-positive` — duplicate groups above threshold | `DQ002-negative` — no duplicate groups | `customers.email` repeats `duplicate.customer@example.com`; `"UsrAccount"."EmailAddress"` repeats `duplicate.user@example.com`. Requires a configured `duplicates` rule. |
| DQ003 | `DQ003-positive` — orphan count above threshold | `DQ003-negative` — no orphans | `inventory.warehouse_id = 9999`, `shipments.order_id = 999999` and `returns.order_id = 999999`; requires a configured `orphans` rule. |
| DQ004 | `DQ004-positive` — violations above threshold | `DQ004-negative` — no violations | `customers.age` contains 250 and -4; `products` has zero/negative prices, `reviews.rating` has 9 and payments/invoices have negative amounts. Requires a configured `range` rule. |
| DQ005 | `DQ005-positive` — invalid email ratio above threshold | `DQ005-negative` — no invalid emails | `customers.email` contains `bad-email-*` and `not-an-email`; `"UsrAccount"."EmailAddress"` contains duplicate addresses. Requires a configured `format` rule with `expected: email`. |
| DQ006 | `DQ006-positive` — invalid CUIT ratio above threshold | `DQ006-negative` — no invalid CUITs | `customers.cuit_text` includes `20-12345678-1` (expected `...-6`) and incremented verifiers; `suppliers.cuit_text` includes `30-61161570-9` (expected `...-8`). Requires a configured `format` rule with `expected: cuil`. |
| DQ007 | `DQ007-positive` — invalid DNI ratio above threshold | `DQ007-negative` — no invalid DNIs | `customers.dni_text` and `employees.dni_text` contain `DNI-<n>` and `123`; requires a configured `format` rule with `expected: dni`. |
| DQ008 | `DQ008-positive` — invalid phone ratio above threshold | `DQ008-negative` — no invalid phones | `customers.phone3` has empty strings and `invalid-phone`; phone values mix `+54 11 ...`, `(011) ...` and `54911...`. Requires a configured `format` rule with `expected: phone`. |
| DQ009 | `DQ009-positive` — outlier count above threshold | `DQ009-negative` — no outliers | `employees.salary_amount`, `orders.total_amount` and `invoices.total_amount` contain values near `99,999,999.99`; requires a configured `outliers` rule. |
| DQ010 | `DQ010-positive` — distinct ratio at or below maximum | `DQ010-negative` — distinct ratio above maximum | `settings.setting_value`, `audit_events.action`, `customers.status_txt` and `employees.status_txt` are constant; requires a configured `cardinality` rule with `max_distinct_ratio`. |
| DQ011 | `DQ011-positive` — distinct ratio at or above minimum | `DQ011-negative` — distinct ratio below minimum | `products.sku` is unique/high cardinality; requires a configured `cardinality` rule with `min_distinct_ratio`. |
| PII001 | `PII001-positive` — email pattern above match ratio | `PII001-negative` — unrelated column | `customers.email`, `employees.email`, `suppliers.contact_email` and `"UsrAccount"."EmailAddress"`. |
| PII002 | `PII002-positive` — phone pattern above match ratio | `PII002-negative` — unrelated column | `customers.phone1`, `phone2`, `phone3` and `suppliers.phone_number`. |
| PII003 | `PII003-positive` — DNI pattern above match ratio | `PII003-negative` — unrelated column | `customers.dni_text` and `employees.dni_text`. |
| PII004 | `PII004-positive` — valid CUIT pattern above match ratio | `PII004-negative` — unrelated column | `customers.cuit_text` and `suppliers.cuit_text`; the CUIT name hint also matches the seeded columns. |
| PII005 | `PII005-positive` — Luhn-valid card pattern above match ratio | `PII005-negative` — unrelated column | Not demonstrated by demo seed — requires Luhn-valid 13-19 digit values in a card-like column such as `card_number` sampled as `credit_card_luhn`. |
| PII006 | `PII006-positive` — unmasked renderer enabled | `PII006-negative` — no renderer setting | Not demonstrated by demo seed — requires the `PII006` setting `show_unmasked: true`. |
| PERF001 | `PERF001-positive` — digest above duration threshold | `PERF001-negative` — fast digest | MySQL and PostgreSQL smoke workloads produce slow `SLEEP`/`pg_sleep` digests above `PERF001.mean_ms`; query digests are ranked by total time and capped at `PERF001.top_n`. |
| PERF002 | `PERF002-positive` — repeated normalized executions of one fingerprint | `PERF002-negative` — single execution | Both smoke workloads execute literal variants that collapse to one digest above `PERF002.min_variants`; digest call counts are used as the normalized executions proxy. |
| PERF003 | `PERF003-positive` — Seq Scan node on a large estimate | `PERF003-negative` — index-only plan | Not demonstrated by demo seed — requires an `EXPLAIN` plan with a `Seq Scan` node estimating at least 10,000 rows. |
| PERF004 | `PERF004-positive` — Sort node on a large estimate | `PERF004-negative` — index-only plan | Not demonstrated by demo seed — requires an `EXPLAIN` plan with a `Sort` node estimating at least 10,000 rows. |
| PERF005 | `PERF005-positive` — Nested Loop node on a large estimate | `PERF005-negative` — index-only plan | Not demonstrated by demo seed — requires an `EXPLAIN` plan with a `Nested Loop` node estimating at least 10,000 rows. |
| MNT001 | `MNT001-positive` — dead space above ratio and size floor | `MNT001-negative` — no dead tuples | Not demonstrated by demo seed — requires `TableStats` with `size_bytes >= 10,000,000` and a dead-row ratio above 0.2, for example on `public.orders`. |
| MNT002 | `MNT002-positive` — PostgreSQL dead-tuple ratio above threshold | `MNT002-negative` — no dead tuples | Not demonstrated by demo seed — requires PostgreSQL `n_dead_tup` ratio above 0.15, for example on `public.orders`. |
| MNT003 | `MNT003-positive` — large table without a recorded vacuum | `MNT003-negative` — vacuum recorded | Not demonstrated by demo seed — requires a PostgreSQL table above 100,000 rows with `last_vacuum` and `last_autovacuum` unset, for example `public.orders`. |
| MNT004 | `MNT004-positive` — large table without recorded statistics | `MNT004-negative` — analyze recorded | Not demonstrated by demo seed — requires `last_analyze` and `last_autoanalyze` absent on a large table such as `public.orders`; the PostgreSQL seed ends with `ANALYZE`. |

## Demo coverage gaps

The following rules have no trigger in the demo seed; the table above states the specific input each one needs:

- IDX003, IDX004: engine index-usage and sequential-scan counters are not seeded.
- DSN006: the mixed identifiers are PascalCase (`"UsrAccount"`, `"LoginName"`), while the detector matches lowercase-leading camelCase.
- DSN008: `products` is wide but only 2 of its 38 columns are nullable.
- PII005: no payment-card values are seeded.
- PII006: renderer masking is configuration only.
- PERF001, PERF002: no slow-query digest rows are seeded in the database itself; both smoke workloads create slow digest rows at seed time, and connector introspection queries are excluded from digest findings.
- PERF003, PERF004, PERF005: these rules consume caller-provided `EXPLAIN` plans, which the seed does not capture.
- MNT001-MNT004: dead tuples, vacuum and analyze timestamps are not seeded as defects; the PostgreSQL seed finishes with `ANALYZE`.

Setup for DQ001-DQ011 lives in declarative rule configuration, not in the seed SQL. The seeded defects listed in the table are the targets such rules must reference.

## Verification

The project-wide pytest configuration marks Docker/testcontainers tests with `integration` and excludes them from the default run. The rule matrix has no Docker dependency.

From `backend/`:

```bash
.venv/Scripts/python -m pytest tests/unit/test_rule_matrix.py -q
.venv/Scripts/python -m ruff check tests/unit/test_rule_matrix.py
.venv/Scripts/python -m ruff format --check tests/unit/test_rule_matrix.py
```

From the repository root, `make coverage-report` publishes separate `backend/coverage-reports/unit.json` and `backend/coverage-reports/integration.json` reports; the integration half requires Docker.

The full-stack smoke test additionally imports all DQ001-DQ011 rules into the flawed demos, runs deterministic workloads, compares flawed and clean scores, and publishes a table with findings by category and explicit analyzer skips.

The module collects 81 tests: 80 parametrized positive/negative cases plus the catalog-coverage check.
