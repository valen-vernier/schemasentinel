"""Initial metadata schema: identity, connections, scans, findings and governance."""

from __future__ import annotations

from alembic import op

revision = "20261129a001"
down_revision = None
branch_labels = None
depends_on = None

UP_SQL = """
CREATE SCHEMA app;

CREATE TABLE app.organizations (
    id UUID PRIMARY KEY,
    name VARCHAR(200) NOT NULL,
    slug VARCHAR(200) NOT NULL UNIQUE,
    white_label JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE app.users (
    id UUID PRIMARY KEY,
    email VARCHAR(320) NOT NULL UNIQUE,
    password_hash VARCHAR(100) NOT NULL,
    full_name VARCHAR(200),
    is_active BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX ix_users_email ON app.users (email);

CREATE TABLE app.memberships (
    id UUID PRIMARY KEY,
    org_id UUID NOT NULL REFERENCES app.organizations(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES app.users(id) ON DELETE CASCADE,
    role VARCHAR(20) NOT NULL CHECK (role IN ('viewer','analyst','admin')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_memberships_org_user UNIQUE (org_id, user_id)
);
CREATE INDEX ix_memberships_user_id ON app.memberships (user_id);
CREATE INDEX ix_memberships_org_id ON app.memberships (org_id);

CREATE TABLE app.connections (
    id UUID PRIMARY KEY,
    org_id UUID NOT NULL REFERENCES app.organizations(id) ON DELETE CASCADE,
    name VARCHAR(200) NOT NULL,
    engine VARCHAR(20) NOT NULL CHECK (engine IN ('postgres','mysql')),
    host VARCHAR(253) NOT NULL,
    port INTEGER NOT NULL,
    database_name VARCHAR(200) NOT NULL,
    username VARCHAR(200) NOT NULL,
    secret_envelope JSONB NOT NULL,
    ssl_mode VARCHAR(30) NOT NULL DEFAULT 'require',
    is_active BOOLEAN NOT NULL DEFAULT true,
    last_tested_at TIMESTAMPTZ,
    created_by UUID REFERENCES app.users(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX ix_connections_org_id_active ON app.connections (org_id, is_active);

CREATE TABLE app.snapshots (
    id UUID PRIMARY KEY,
    org_id UUID NOT NULL REFERENCES app.organizations(id) ON DELETE CASCADE,
    connection_id UUID NOT NULL REFERENCES app.connections(id) ON DELETE CASCADE,
    captured_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    schema_json JSONB NOT NULL DEFAULT '{}'::jsonb
);
CREATE INDEX ix_snapshots_connection_captured ON app.snapshots (connection_id, captured_at DESC);

CREATE TABLE app.scans (
    id UUID PRIMARY KEY,
    org_id UUID NOT NULL REFERENCES app.organizations(id) ON DELETE CASCADE,
    connection_id UUID NOT NULL REFERENCES app.connections(id) ON DELETE CASCADE,
    snapshot_id UUID REFERENCES app.snapshots(id),
    status VARCHAR(20) NOT NULL DEFAULT 'queued'
        CHECK (status IN ('queued','running','done','failed','cancelled')),
    stage VARCHAR(60) NOT NULL DEFAULT 'connecting',
    progress INTEGER NOT NULL DEFAULT 0 CHECK (progress BETWEEN 0 AND 100),
    score NUMERIC(5,2),
    error JSONB,
    triggered_by UUID REFERENCES app.users(id),
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at TIMESTAMPTZ
);
CREATE INDEX ix_scans_org_started ON app.scans (org_id, started_at DESC);
CREATE INDEX ix_scans_connection_started ON app.scans (connection_id, started_at DESC);

CREATE TABLE app.findings (
    id UUID NOT NULL,
    scan_id UUID NOT NULL REFERENCES app.scans(id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    rule_id VARCHAR(20) NOT NULL,
    category VARCHAR(40) NOT NULL,
    severity VARCHAR(20) NOT NULL CHECK (severity IN ('critical','high','medium','low')),
    object_ref VARCHAR(500) NOT NULL,
    title VARCHAR(300) NOT NULL,
    description TEXT NOT NULL,
    evidence JSONB NOT NULL DEFAULT '{}'::jsonb,
    recommendation TEXT NOT NULL,
    suggested_sql TEXT,
    status VARCHAR(20) NOT NULL DEFAULT 'open' CHECK (status IN ('open','ignored','resolved')),
    PRIMARY KEY (id, created_at)
) PARTITION BY RANGE (created_at);

CREATE TABLE app.findings_2026_11 PARTITION OF app.findings
    FOR VALUES FROM ('2026-11-01') TO ('2026-12-01');
CREATE TABLE app.findings_2026_12 PARTITION OF app.findings
    FOR VALUES FROM ('2026-12-01') TO ('2027-01-01');
CREATE TABLE app.findings_2027_01 PARTITION OF app.findings
    FOR VALUES FROM ('2027-01-01') TO ('2027-02-01');
CREATE TABLE app.findings_default PARTITION OF app.findings DEFAULT;

CREATE INDEX ix_findings_scan_severity ON app.findings (scan_id, severity, created_at);
CREATE INDEX ix_findings_object_ref ON app.findings (object_ref);
CREATE INDEX ix_findings_rule_id ON app.findings (rule_id);

CREATE TABLE app.score_categories (
    scan_id UUID NOT NULL REFERENCES app.scans(id) ON DELETE CASCADE,
    category VARCHAR(40) NOT NULL,
    score NUMERIC(5,2) NOT NULL,
    penalty NUMERIC(8,2) NOT NULL,
    PRIMARY KEY (scan_id, category)
);

CREATE TABLE app.data_dictionary (
    id UUID PRIMARY KEY,
    snapshot_id UUID NOT NULL REFERENCES app.snapshots(id) ON DELETE CASCADE,
    schema_name VARCHAR(200) NOT NULL,
    table_name VARCHAR(200) NOT NULL,
    column_name VARCHAR(200) NOT NULL,
    data_type VARCHAR(100) NOT NULL,
    nullable BOOLEAN NOT NULL DEFAULT true,
    pii_kind VARCHAR(40),
    stats JSONB NOT NULL DEFAULT '{}'::jsonb
);
CREATE INDEX ix_data_dictionary_snapshot
    ON app.data_dictionary (snapshot_id, table_name, column_name);

CREATE TABLE app.reports (
    id UUID PRIMARY KEY,
    scan_id UUID NOT NULL REFERENCES app.scans(id) ON DELETE CASCADE,
    format VARCHAR(10) NOT NULL,
    storage_path VARCHAR(500) NOT NULL,
    created_by UUID REFERENCES app.users(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX ix_reports_scan ON app.reports (scan_id);

CREATE TABLE app.rule_configs (
    id UUID PRIMARY KEY,
    org_id UUID NOT NULL REFERENCES app.organizations(id) ON DELETE CASCADE,
    rule_id VARCHAR(20) NOT NULL,
    enabled BOOLEAN NOT NULL DEFAULT true,
    severity_override VARCHAR(20),
    config JSONB NOT NULL DEFAULT '{}'::jsonb,
    CONSTRAINT uq_rule_configs_org_rule UNIQUE (org_id, rule_id)
);

CREATE TABLE app.quality_rules (
    id UUID PRIMARY KEY,
    org_id UUID NOT NULL REFERENCES app.organizations(id) ON DELETE CASCADE,
    connection_id UUID REFERENCES app.connections(id),
    name VARCHAR(200) NOT NULL,
    object_ref VARCHAR(500) NOT NULL,
    rule_kind VARCHAR(40) NOT NULL CHECK (rule_kind IN
        ('null_ratio','duplicates','orphans','range','format','outliers','cardinality')),
    config JSONB NOT NULL DEFAULT '{}'::jsonb,
    enabled BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX ix_quality_rules_org ON app.quality_rules (org_id, enabled);

CREATE TABLE app.schedules (
    id UUID PRIMARY KEY,
    connection_id UUID NOT NULL REFERENCES app.connections(id) ON DELETE CASCADE,
    cron VARCHAR(100) NOT NULL,
    enabled BOOLEAN NOT NULL DEFAULT true,
    next_run_at TIMESTAMPTZ,
    alert_threshold INTEGER NOT NULL DEFAULT 10,
    created_by UUID REFERENCES app.users(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX ix_schedules_due ON app.schedules (enabled, next_run_at);

CREATE TABLE app.alerts (
    id UUID PRIMARY KEY,
    org_id UUID NOT NULL REFERENCES app.organizations(id) ON DELETE CASCADE,
    schedule_id UUID REFERENCES app.schedules(id),
    channel VARCHAR(20) NOT NULL CHECK (channel IN ('email','webhook')),
    target VARCHAR(500) NOT NULL,
    enabled BOOLEAN NOT NULL DEFAULT true
);
CREATE INDEX ix_alerts_schedule ON app.alerts (schedule_id);

CREATE TABLE app.alert_events (
    id UUID PRIMARY KEY,
    scan_id UUID NOT NULL REFERENCES app.scans(id) ON DELETE CASCADE,
    channel VARCHAR(20) NOT NULL,
    status VARCHAR(20) NOT NULL,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX ix_alert_events_scan ON app.alert_events (scan_id);

CREATE TABLE app.audit_log (
    id UUID PRIMARY KEY,
    org_id UUID NOT NULL REFERENCES app.organizations(id) ON DELETE CASCADE,
    actor_id UUID REFERENCES app.users(id),
    action VARCHAR(100) NOT NULL,
    object_type VARCHAR(100) NOT NULL,
    object_id VARCHAR(100),
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX ix_audit_log_org_created ON app.audit_log (org_id, created_at DESC);

CREATE OR REPLACE FUNCTION app.fn_audit_trigger() RETURNS trigger AS $$
DECLARE
    v_org UUID;
    v_id UUID;
BEGIN
    IF TG_OP = 'DELETE' THEN
        v_org := OLD.org_id;
        v_id := OLD.id;
    ELSE
        v_org := NEW.org_id;
        v_id := NEW.id;
    END IF;
    INSERT INTO app.audit_log (id, org_id, action, object_type, object_id, metadata)
    VALUES (gen_random_uuid(), v_org, TG_TABLE_NAME || '.' || lower(TG_OP), TG_TABLE_NAME,
            v_id::text, jsonb_build_object('operation', TG_OP));
    RETURN COALESCE(NEW, OLD);
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_connections_audit AFTER INSERT OR UPDATE OR DELETE ON app.connections
    FOR EACH ROW EXECUTE FUNCTION app.fn_audit_trigger();
CREATE TRIGGER trg_scans_audit AFTER INSERT OR UPDATE ON app.scans
    FOR EACH ROW EXECUTE FUNCTION app.fn_audit_trigger();

CREATE MATERIALIZED VIEW app.mv_score_trends AS
SELECT
    s.connection_id,
    s.id AS scan_id,
    s.started_at,
    s.score,
    LAG(s.score) OVER (PARTITION BY s.connection_id ORDER BY s.started_at) AS previous_score
FROM app.scans s
WHERE s.score IS NOT NULL;
CREATE UNIQUE INDEX ux_mv_score_trends_scan ON app.mv_score_trends (scan_id);
CREATE INDEX ix_mv_score_trends_connection ON app.mv_score_trends (connection_id, started_at);
"""

DOWN_SQL = """
DROP MATERIALIZED VIEW IF EXISTS app.mv_score_trends;
DROP TRIGGER IF EXISTS trg_scans_audit ON app.scans;
DROP TRIGGER IF EXISTS trg_connections_audit ON app.connections;
DROP FUNCTION IF EXISTS app.fn_audit_trigger();
DROP TABLE IF EXISTS app.audit_log;
DROP TABLE IF EXISTS app.alert_events;
DROP TABLE IF EXISTS app.alerts;
DROP TABLE IF EXISTS app.schedules;
DROP TABLE IF EXISTS app.quality_rules;
DROP TABLE IF EXISTS app.rule_configs;
DROP TABLE IF EXISTS app.reports;
DROP TABLE IF EXISTS app.data_dictionary;
DROP TABLE IF EXISTS app.score_categories;
DROP TABLE IF EXISTS app.findings;
DROP TABLE IF EXISTS app.scans;
DROP TABLE IF EXISTS app.snapshots;
DROP TABLE IF EXISTS app.connections;
DROP TABLE IF EXISTS app.memberships;
DROP TABLE IF EXISTS app.users;
DROP TABLE IF EXISTS app.organizations;
DROP SCHEMA IF EXISTS app CASCADE;
"""


def upgrade() -> None:
    """Create the complete metadata schema."""
    op.execute(UP_SQL)


def downgrade() -> None:
    """Remove the metadata schema."""
    op.execute(DOWN_SQL)
