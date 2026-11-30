"""Store analyzer skips in a dedicated scan status table."""

from __future__ import annotations

from alembic import op

revision = "20261130a002"
down_revision = "20261130a001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Replace the scan JSON skip ledger with individual status records."""
    op.execute(
        """
        CREATE TABLE app.scan_analyzer_status (
            id UUID PRIMARY KEY,
            scan_id UUID NOT NULL REFERENCES app.scans(id) ON DELETE CASCADE,
            rule_id VARCHAR(20) NOT NULL,
            category VARCHAR(40) NOT NULL,
            analyzer VARCHAR(80) NOT NULL,
            reason VARCHAR(120) NOT NULL,
            status VARCHAR(20) NOT NULL DEFAULT 'not_analyzed',
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT ck_scan_analyzer_status_status CHECK (status IN ('not_analyzed'))
        )
        """
    )
    op.execute("CREATE INDEX ix_scan_analyzer_status_scan ON app.scan_analyzer_status (scan_id)")
    op.execute("ALTER TABLE app.scans DROP COLUMN analyzers_skipped")


def downgrade() -> None:
    """Restore the JSON skip ledger and drop the status table."""
    op.execute("ALTER TABLE app.scans ADD COLUMN analyzers_skipped JSONB NOT NULL DEFAULT '[]'::jsonb")
    op.execute("DROP INDEX IF EXISTS app.ix_scan_analyzer_status_scan")
    op.execute("DROP TABLE IF EXISTS app.scan_analyzer_status")
