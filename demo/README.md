# Demo de SchemaSentinel / SchemaSentinel demo

Este directorio contiene los scripts de inicialización para las dos bases de datos de demostración. Cada motor crea **28 tablas** y unos **128.000 registros sintéticos** generados sólo con SQL determinista (CTEs recursivas + hashes `md5`/`CRC32` módulo N; no se usa `RAND()`). Los datos repetibles permiten comparar informes entre ejecuciones.

## Credenciales

| Uso | PostgreSQL | MySQL |
| --- | --- | --- |
| Lectura/escritura | `demo` / `demo` | `demo` / `demo` |
| Escaneo de sólo lectura | `demo_ro` / `demo_ro` | `demo_ro` / `demo_ro` |
| Administración manual | `demo` (superusuario del contenedor) | `root` / `demo-root` |

El usuario/rol `demo_ro` existe únicamente para probar los escaneos con privilegios mínimos: tiene `CONNECT` y `SELECT`, sin permisos de escritura, `CREATEDB`, `CREATEROLE` ni `SUPERUSER`.

## Carga

Con `docker compose up -d demo-postgres demo-mysql` sobre volúmenes vacíos, los archivos `01_schema.sql` se montan en `/docker-entrypoint-initdb.d` y se ejecutan automáticamente. Para volver a cargar desde cero:

```bash
docker compose down -v demo-postgres demo-mysql
docker compose up -d demo-postgres demo-mysql
```

Carga manual (los scripts son reejecutables: primero eliminan y recrean las tablas):

```bash
# PostgreSQL: ejecutar como el usuario propietario de la base (demo es superusuario en la imagen oficial)
docker compose exec -T demo-postgres psql -U demo -d demo -f /docker-entrypoint-initdb.d/01_schema.sql

# MySQL: crear usuarios requiere privilegios de administrador, por eso se usa root
docker compose exec -T demo-mysql mysql -uroot -pdemo-root demo < demo/mysql/01_schema.sql
```

Si se ejecutan los scripts desde el host en lugar del contenedor, reemplace la ruta `/docker-entrypoint-initdb.d/01_schema.sql` por `demo/postgres/01_schema.sql` o `demo/mysql/01_schema.sql` según corresponda.

---

This directory contains the init scripts for the two demo databases. Each engine creates **28 tables** and about **128,000 synthetic rows** generated with deterministic SQL only (recursive CTEs plus `md5`/`CRC32` hash modulo N; no `RAND()`). Repeatable data keeps sample reports comparable across runs.

## Credentials

| Purpose | PostgreSQL | MySQL |
| --- | --- | --- |
| Read/write | `demo` / `demo` | `demo` / `demo` |
| Read-only scan | `demo_ro` / `demo_ro` | `demo_ro` / `demo_ro` |
| Manual administration | `demo` (container superuser) | `root` / `demo-root` |

The `demo_ro` role/user exists only for least-privilege scan testing: `CONNECT` + `SELECT`, with no write grants, `CREATEDB`, `CREATEROLE` or `SUPERUSER`.

## Loading

With fresh volumes, `docker compose up -d demo-postgres demo-mysql` mounts `01_schema.sql` into `/docker-entrypoint-initdb.d` and runs them automatically. To reload from scratch:

```bash
docker compose down -v demo-postgres demo-mysql
docker compose up -d demo-postgres demo-mysql
```

Manual load (scripts are re-runnable: they drop and recreate the tables):

```bash
# PostgreSQL: run as the database owner (demo is a superuser in the official image)
docker compose exec -T demo-postgres psql -U demo -d demo -f /docker-entrypoint-initdb.d/01_schema.sql

# MySQL: creating users requires admin privileges, so root is used
docker compose exec -T demo-mysql mysql -uroot -pdemo-root demo < demo/mysql/01_schema.sql
```

When running from the host, replace `/docker-entrypoint-initdb.d/01_schema.sql` with `demo/postgres/01_schema.sql` or `demo/mysql/01_schema.sql` as appropriate.

## Seeded defects / Defectos sembrados

| Category | Location |
| --- | --- |
| Foreign keys without supporting indexes | PostgreSQL: `order_items.order_id`, `invoices.order_id`, `cart_items.cart_id`, `categories.parent_category_id`, `reviews.customer_id`. MySQL: InnoDB auto-indexes declared FKs, so IDX001 is not expected on declared constraints; `shipments.order_id`, `returns.order_id`, `inventory.warehouse_id` and `audit_events.entity_id` are logical columns used for orphan demonstrations, not declared FKs. |
| Duplicate/redundant prefix indexes | `customers(email)` + `customers(email, created_at)`; `products(name)` + `products(name, category_id)`; `orders(customer_id)` + `orders(customer_id, status_txt)`. |
| Table without primary key | `audit_events`, `legacy_notes_dump`. |
| CSV in a single column | `products.tags` (`electronics,featured`, `home,clearance,sale`, ...). |
| Repeating columns | `customers.phone1`, `phone2`, `phone3`. |
| Dates stored as VARCHAR | `employees.hire_date_text`, `customers.birth_date_text`, `orders.order_date_text`, `legacy_notes_dump.imported_at`. |
| Money stored as FLOAT/DOUBLE | `products.cost_double`, `products.list_price_double`, `payments.amount_float`. |
| Nullable but always populated | `customers.middle_name`, `products.short_description`. |
| Inconsistent naming | Table `"UsrAccount"` with `"UsrID"`, `"LoginName"`, `"IsActive"`, `"CreatedAt"` (CamelCase vs snake_case). |
| Wide table | `products` has 38 columns. |
| Missing audit timestamps | `settings`, `inventory`, `legacy_notes_dump` have no `created_at`/`updated_at`; `"UsrAccount"` uses CamelCase `CreatedAt`/`UpdatedAt` only. |
| Orphans in unenforced relations | `inventory.warehouse_id = 9999`, `shipments.order_id = 999999`, `returns.order_id = 999999`. |
| Invalid CUIT check digits | `customers.cuit_text` includes `20-12345678-1` (expected `...-6`) and rows with the computed verifier incremented; `suppliers.cuit_text` includes `30-61161570-9` (expected `...-8`). |
| Invalid/duplicate emails | `bad-email-*`, `not-an-email`, repeated `duplicate.customer@example.com` and `duplicate.user@example.com`. |
| DNI/phone format issues | `DNI-<n>`, `123`, `invalid-phone`, empty `phone3`, mixed `+54 11 ...` / `(011) ...` / `54911...` formats. |
| Out-of-range values | Negative/zero prices, negative inventory, ages `250` and `-4`, rating `9`, negative invoice/payment amounts. |
| Outliers | Salaries and order/invoice totals around `99,999,999.99`. |
| Low/high cardinality anomalies | `settings.setting_value` and `audit_events.action` are constant; `customers.status_txt` and `employees.status_txt` are constant; `products.sku` is unique/high cardinality; `products.color` is almost always `Black`. |
| Junk table | `legacy_notes_dump` has no key, no relationships and no conventional timestamps. |

PostgreSQL additionally enables `pg_stat_statements` via `ALTER SYSTEM` during initialization and creates the extension for the read-only role; the smoke test waits for the final server to report the preload before running workloads. MySQL requires no plugin.
