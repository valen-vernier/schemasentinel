# Security

SchemaSentinel audits external databases but never owns them. This document is the developer-facing security contract; user-facing UI and report strings are Spanish (es-AR). No real secret, DSN password or sampled PII value belongs in this repository, a log line or an issue.

## Threat model

| Threat | Scenario | Mitigation |
| --- | --- | --- |
| SSRF | A user submits an internal or cloud metadata host as a target DSN. | Resolve the hostname before connecting, check the resolved IP against configurable allow and deny CIDR lists, block link-local and metadata ranges, re-resolve on every connection and enforce egress firewalling at deployment level. |
| Credential theft | Connection passwords are read from source, logs or a compromised metadata database. | Credentials are Fernet-encrypted with keyed envelope versioning, loaded from a secret manager, redacted from DSNs and structured logs, and rotatable without downtime. JWT secrets are separate from Fernet keys. |
| SQL injection via sampled values | A sampled value containing quotes or SQL fragments is interpolated into a profiling query or stored as evidence. | Catalog identifiers come from introspection and are allowlisted; all sampling queries are parameterized; values are treated as data, never interpolated, and only masked patterns and counts are persisted. |
| PII leakage | Email, document numbers or card numbers reach metadata, logs, exports or screenshots. | PII classifiers tag columns in the data dictionary, analyzers emit masked evidence only, sample row limits are hard caps, reports re-apply masking and log redaction rejects raw sampled rows. |
| Multi-tenancy | One organization reads another organization's connections, findings or reports. | Every tenant-scoped table carries `org_id`; repositories always filter by the authenticated membership; child rows are validated against the parent organization; audit log triggers record actor and organization. |
| Malicious suggested SQL | A crafted table name produces destructive remediation SQL that someone later pastes into a production console. | Suggested SQL is stored and rendered as inert text, generated from catalog identifiers only, clearly marked advisory, and never passed to a database driver, shell or scheduler. |
| DoS via expensive queries | A huge table or pathological query exhausts the worker, the target database or Redis. | Read-only transactions, statement and idle timeouts, hard row caps, EXPLAIN cost guards, worker concurrency limits, rate-limit counters and connection-level resource limits bound each audit. |

## Read-only role creation

Run these scripts as a database administrator in the **target** database, not in the SchemaSentinel metadata database. Replace `<from-secret-manager>` with a value injected at deploy time; never store that value in Git, `.env` examples, shell history or tickets. Narrow host patterns and database names to the audited scope.

### PostgreSQL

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

If `pg_stat_statements` is installed and PERF001 is enabled, grant `SELECT` on that view only. Do not grant `pg_monitor`, `SUPERUSER`, `CREATEDB`, `CREATEROLE`, `REPLICATION` or any `INSERT`, `UPDATE`, `DELETE`, `TRUNCATE` or DDL privilege.

Verify before saving the connection:

```sql
SELECT rolname, rolsuper, rolcreatedb, rolcreaterole, rolreplication
FROM pg_roles
WHERE rolname = 'sentinel_ro';
```

All privilege flags must be `false`. The connector also calls its own read-only verification and rejects write-capable roles even if the grant script was bypassed.

### MySQL

```sql
CREATE USER 'sentinel_ro'@'%' IDENTIFIED BY '<from-secret-manager>';
REVOKE ALL PRIVILEGES, GRANT OPTION FROM 'sentinel_ro'@'%';
GRANT SELECT, SHOW VIEW ON `appdb`.* TO 'sentinel_ro'@'%';
FLUSH PRIVILEGES;
```

If PERF001 reads digest statistics, add the narrow grant below after confirming the schema exists:

```sql
GRANT SELECT ON performance_schema.events_statements_summary_by_digest TO 'sentinel_ro'@'%';
FLUSH PRIVILEGES;
```

Verify with `SHOW GRANTS FOR 'sentinel_ro'@'%';`. The result must contain only `SELECT`, `SHOW VIEW` and the optional digest grant. Reject `INSERT`, `UPDATE`, `DELETE`, `CREATE`, `DROP`, `ALTER`, `PROCESS`, `SUPER` and `WITH GRANT OPTION`. The connector sets a session-level read-only transaction (`SET SESSION TRANSACTION READ ONLY`) and applies `MAX_EXECUTION_TIME`; these are defense in depth, not a substitute for least-privilege grants.

## Fernet key rotation

Credentials use `SENTINEL_FERNET_KEYS` as a comma-separated list of `kid:base64-fernet-key` entries, with the first entry active for new writes. The parser does not enforce a maximum key count. Rotation keeps old keys readable until every row is rewrapped.

1. Take a verified backup of the metadata database and confirm restore procedures before starting.
2. Generate a new key locally and place it directly into the secret manager:

   ```bash
   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   ```

3. Set the variable to `<new-kid>:<new-key>,<old-kid>:<old-key>` in the secret manager. Do not print the value in CI logs or commit it.
4. Restart the API and worker together so both use the same ordered key list.
5. Rewrap credentials by rewriting each affected connection row so it is encrypted with the active key; monitor the count of rows still using the old `kid`. v1.0.0 has no dedicated rewrap endpoint or worker job. The rewrite path reads ciphertext, re-encrypts it and writes only the new envelope version; it never logs plaintext.
6. When no row references the old `kid`, remove it from the list and restart again.
7. If exposure is suspected, revoke the old key immediately after rewrap, rotate any related JWT secret as a separate step and open an incident record.

## Incident response

Report suspected issues to `security@schemasentinel.invalid` (placeholder; replace with the operated security mailbox). Include organization ID, scan or connection ID, timestamps and the observed impact. Never attach raw DSNs, credentials, sampled rows or unmasked report exports to a ticket.

Containment order: disable the affected connection, revoke the target role if needed, rotate Fernet and JWT secrets as appropriate, preserve audit logs and metadata snapshots, notify the affected organization, then publish a blameless postmortem with corrective actions.

## Residual risks

- A read-only role with broad `SELECT` access can still expose sensitive tables if the target owner granted access too widely.
- Rare values can be re-identifiable even after masking; low-frequency prefixes and pattern lengths remain in evidence.
- DNS rebinding or a compromised resolver can weaken host allowlisting unless egress filtering is also enforced.
- Catalog introspection on very large schemas can be slow even with timeouts and row caps.
- Heuristic PII and design detectors produce false positives and false negatives; human review is required.
- Advisory SQL may still be unsafe if applied without a backup, a maintenance window and DBA review.
- Exported reports and browser screenshots leave the platform's access controls and must be handled by the client.
- WebSocket progress messages are authorized per scan, but browser extensions or local malware can observe rendered client data.
