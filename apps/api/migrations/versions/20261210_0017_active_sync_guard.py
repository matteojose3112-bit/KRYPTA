"""Prevent overlapping active sync runs per workspace/provider."""
from alembic import op
import sqlalchemy as sa

revision = "20261210_0017"
down_revision = "20261209_0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "uq_integration_sync_active_workspace_provider",
        "integration_sync_runs",
        ["workspace_id", "provider"],
        unique=True,
        sqlite_where=sa.text("status IN ('queued', 'running', 'retrying')"),
        postgresql_where=sa.text("status IN ('queued', 'running', 'retrying')"),
    )


def downgrade() -> None:
    op.drop_index("uq_integration_sync_active_workspace_provider", table_name="integration_sync_runs")
