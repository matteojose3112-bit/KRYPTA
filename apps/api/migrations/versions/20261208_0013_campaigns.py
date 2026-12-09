"""Add workspace campaigns and lead attribution."""
from alembic import op
import sqlalchemy as sa

revision = "20261208_0013"
down_revision = "20261208_0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "campaigns",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("channel", sa.String(40), nullable=False),
        sa.Column("source", sa.String(100)),
        sa.Column("medium", sa.String(100)),
        sa.Column("campaign_code", sa.String(120)),
        sa.Column("content", sa.String(160)),
        sa.Column("term", sa.String(160)),
        sa.Column("landing_url", sa.String(1000)),
        sa.Column("budget", sa.Numeric(14, 2), nullable=False, server_default="0"),
        sa.Column("spend", sa.Numeric(14, 2), nullable=False, server_default="0"),
        sa.Column("currency", sa.String(3), nullable=False, server_default="USD"),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column("start_date", sa.Date()),
        sa.Column("end_date", sa.Date()),
        sa.Column("notes", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("workspace_id", "name", name="uq_campaigns_workspace_name"),
    )
    op.create_index("ix_campaigns_workspace_id", "campaigns", ["workspace_id"])
    op.create_index("ix_campaigns_status", "campaigns", ["status"])
    with op.batch_alter_table("leads") as batch:
        batch.add_column(sa.Column("campaign_id", sa.Uuid(), nullable=True))
        batch.create_foreign_key("fk_leads_campaign_id_campaigns", "campaigns", ["campaign_id"], ["id"], ondelete="SET NULL")
    op.create_index("ix_leads_campaign_id", "leads", ["campaign_id"])


def downgrade() -> None:
    op.drop_index("ix_leads_campaign_id", table_name="leads")
    with op.batch_alter_table("leads") as batch:
        batch.drop_constraint("fk_leads_campaign_id_campaigns", type_="foreignkey")
        batch.drop_column("campaign_id")
    op.drop_index("ix_campaigns_status", table_name="campaigns")
    op.drop_index("ix_campaigns_workspace_id", table_name="campaigns")
    op.drop_table("campaigns")
