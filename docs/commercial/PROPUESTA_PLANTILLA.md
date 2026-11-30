# Propuesta de auditoría — plantilla (es-AR)

> Plantilla reusable. Completar los campos entre `<...>` y borrar las notas antes de enviarla. Los precios son sugerencias, no cotizaciones firmes; ver [COMMERCIAL.md](../COMMERCIAL.md). Las cifras técnicas se toman de [PROJECT_FACTS.md](../PROJECT_FACTS.md).

**Cliente:** `<nombre de la organización>`  
**Fecha:** `<fecha>`  
**Contacto técnico:** `<nombre, correo>`  
**Propuesta válida hasta:** `<fecha>`

## 1. Contexto

`<Breve descripción del sistema, motores, entornos y motivo de la auditoría: pre-producción, revisión trimestral, due diligence, mapeo de datos personales, etc.>`

## 2. Alcance

- Motores incluidos: PostgreSQL / MySQL (tachar lo que no corresponda).
- Conexiones incluidas: `<n>` (entornos y bases: `<nombres>`).
- Categorías auditadas: indexes, design, data_quality, pii, performance, maintenance.
- Ventana de escaneo acordada: `<horario y zona horaria>`.
- Reglas de calidad de datos a configurar: `<columnas y umbrales acordados>`.
- Fuera de alcance: ejecución de SQL sugerido, cambios en esquema o datos, auditoría de seguridad de privilegios (`SEC001`–`SEC003` no están implementadas).

## 3. Entregables

1. Escaneo de solo lectura con el catálogo de reglas vigente.
2. Informe PDF en español con score por categoría, hallazgos priorizados, evidencia enmascarada y SQL sugerido (texto advisory, nunca ejecutado).
3. Exportación HTML y XLSX de los hallazgos.
4. Sesión de revisión de `<60>` minutos con el equipo técnico.
5. Plan de priorización: qué corregir primero, qué requiere ventana de mantenimiento y qué aceptar como riesgo documentado.

Entrega objetivo: **48 h hábiles** desde que el cliente confirma el acceso de solo lectura y el alcance.

## 4. Supuestos y requisitos de acceso

- El cliente crea el rol de solo lectura en la base **destino** (no en la metadata de SchemaSentinel) según los scripts de abajo.
- El acceso se restringe a las IPs acordadas y se revoca al finalizar el compromiso.
- PERF001/PERF002 requieren `pg_stat_statements` o `performance_schema` con permisos específicos; si no están disponibles se registran como `not_analyzed`, no como "sin problemas".
- SchemaSentinel no modifica datos ni ejecuta el SQL sugerido.
- El cliente designa una persona para validar los hallazgos de negocio.

### PostgreSQL — rol `sentinel_ro`

Ejecutar como administrador de la base destino. Reemplazar `<from-secret-manager>` por un valor inyectado en el momento del despliegue; no guardarlo en Git, `.env`, historial de shell ni tickets.

```sql
CREATE ROLE sentinel_ro LOGIN PASSWORD '<from-secret-manager>';
ALTER ROLE sentinel_ro SET default_transaction_read_only = on;
ALTER ROLE sentinel_ro SET statement_timeout = '5s';
ALTER ROLE sentinel_ro SET idle_in_transaction_session_timeout = '10s';
REVOKE TEMP ON DATABASE appdb FROM PUBLIC;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT CONNECT ON DATABASE appdb TO sentinel_ro;
GRANT USAGE ON SCHEMA public TO sentinel_ro;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO sentinel_ro;
GRANT SELECT ON ALL SEQUENCES IN SCHEMA public TO sentinel_ro;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO sentinel_ro;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON SEQUENCES TO sentinel_ro;
GRANT pg_read_all_stats TO sentinel_ro;
```

Si `pg_stat_statements` está instalado y PERF001 está habilitado, otorgar sólo `SELECT` sobre esa vista. No otorgar `pg_monitor`, `SUPERUSER`, `CREATEDB`, `CREATEROLE`, `REPLICATION` ni privilegios de escritura/DDL.

Verificación previa:

```sql
SELECT rolname, rolsuper, rolcreatedb, rolcreaterole, rolreplication
FROM pg_roles
WHERE rolname = 'sentinel_ro';
```

Todos los flags deben ser `false`. El conector también hace su propia verificación y rechaza roles con capacidad de escritura.

### MySQL — usuario `sentinel_ro`

```sql
CREATE USER 'sentinel_ro'@'%' IDENTIFIED BY '<from-secret-manager>';
REVOKE ALL PRIVILEGES, GRANT OPTION FROM 'sentinel_ro'@'%';
GRANT SELECT, SHOW VIEW ON `appdb`.* TO 'sentinel_ro'@'%';
FLUSH PRIVILEGES;
```

Si PERF001 consume digests, otorgar además, luego de confirmar que el esquema existe:

```sql
GRANT SELECT ON performance_schema.events_statements_summary_by_digest TO 'sentinel_ro'@'%';
FLUSH PRIVILEGES;
```

Verificar con `SHOW GRANTS FOR 'sentinel_ro'@'%';`. No debe aparecer `INSERT`, `UPDATE`, `DELETE`, `CREATE`, `DROP`, `ALTER`, `PROCESS`, `SUPER` ni `WITH GRANT OPTION`.

## 5. Inversión sugerida

| Ítem | Precio sugerido (USD) | Confirmar |
| --- | --- | --- |
| Auditoría (1 conexión, 48 h) | USD 250–600 | `<importe final>` |
| Auditoría + remediación | USD 600–1800 o USD 20–35/h | `<importe final>` |
| Monitoreo mensual | USD 60–150 por base/mes | `<importe final>` |
| Licencia self-hosted | USD 400–1000 | `<importe final>` |
| White-label | USD 800–2000 | `<importe final>` |

Impuestos, FX y condiciones de pago: `<completar según jurisdicción; no usar conversiones publicadas>`.

## 6. Cronograma sugerido (48 h)

| Hito | Responsable | Plazo |
| --- | --- | --- |
| Firma de alcance y creación del rol de solo lectura | Cliente + consultor | Hasta T+4 h |
| Verificación de permisos y configuración de reglas de calidad | Consultor | Hasta T+12 h |
| Escaneo, validación de hallazgos y revisión con el equipo técnico | Consultor + cliente | Hasta T+30 h |
| Entrega del informe y del plan de priorización | Consultor | Hasta T+48 h |

## 7. Términos y aceptación

- El informe se considera entregado cuando el cliente recibe el PDF y el plan de priorización en los canales acordados.
- Cambios de alcance (más conexiones, más bases, nuevos umbrales) se cotizan por separado.
- El cliente puede solicitar una revisión de hallazgos dentro de `<n>` días hábiles posteriores a la entrega.
- El acceso de solo lectura se revoca al finalizar; SchemaSentinel no conserva credenciales en texto plano.
- El SQL sugerido requiere aprobación, backup y ventana de mantenimiento del dueño de la base antes de aplicarse.

## 8. Confidencialidad

- El consultor no reproducirá datos reales de clientes, DSNs, credenciales ni valores de PII sin enmascarar en informes, tickets, capturas ni material de marketing.
- Los informes de ejemplo públicos usan bases sintéticas de demostración; ver [docs/samples](../samples/README.md).
- Ambas partes pueden acordar un NDA antes del acceso. `<Completar si corresponde.>`
