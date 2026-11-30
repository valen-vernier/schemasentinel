"""Record analyzers that were skipped because runtime evidence was unavailable."""

from __future__ import annotations

from alembic import op

revision = "20261130a001"
down_revision = "20261129a001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add the analyzer skip ledger to scans."""
    op.execute("ALTER TABLE app.scans ADD COLUMN analyzers_skipped JSONB NOT NULL DEFAULT '[]'::jsonb")


def downgrade() -> None:
    """Remove the analyzer skip ledger from scans."""
    op.execute("ALTER TABLE app.scans DROP COLUMN analyzers_skipped")
