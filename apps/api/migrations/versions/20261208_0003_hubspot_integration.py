"""Add encrypted HubSpot connections and synchronization records."""
from alembic import op
import sqlalchemy as sa

revision = "20261208_0003"
down_revision = "20261208_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "hubspot_connections",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("portal_id", sa.String(40), nullable=True),
        sa.Column("access_token_encrypted", sa.Text(), nullable=False),
        sa.Column("refresh_token_encrypted", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("scopes", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(20), nullable=False, server_default="connected"),
        sa.Column("last_sync_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_table(
        "hubspot_object_maps",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("object_type", sa.String(30), nullable=False),
        sa.Column("remote_id", sa.String(80), nullable=False),
        sa.Column("local_id", sa.Uuid(), nullable=False),
        sa.Column("remote_updated_at", sa.String(50), nullable=True),
        sa.Column("synced_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("workspace_id", "object_type", "remote_id", name="uq_hubspot_remote_object"),
    )
    op.create_index("ix_hubspot_object_maps_workspace_id", "hubspot_object_maps", ["workspace_id"])
    op.create_table(
        "integration_sync_runs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider", sa.String(30), nullable=False),
        sa.Column("object_type", sa.String(30), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("imported_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("skipped_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_integration_sync_runs_workspace_id", "integration_sync_runs", ["workspace_id"])


def downgrade() -> None:
    op.drop_index("ix_integration_sync_runs_workspace_id", table_name="integration_sync_runs")
    op.drop_table("integration_sync_runs")
    op.drop_index("ix_hubspot_object_maps_workspace_id", table_name="hubspot_object_maps")
    op.drop_table("hubspot_object_maps")
    op.drop_table("hubspot_connections")
