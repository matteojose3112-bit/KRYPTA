"""Add workspace-scoped reusable Gmail templates."""
from alembic import op
import sqlalchemy as sa

revision = "20261208_0010"
down_revision = "20261208_0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "gmail_templates",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("subject", sa.String(250), nullable=False),
        sa.Column("body_text", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("workspace_id", "name", name="uq_gmail_template_workspace_name"),
    )
    op.create_index("ix_gmail_templates_workspace_id", "gmail_templates", ["workspace_id"])


def downgrade() -> None:
    op.drop_index("ix_gmail_templates_workspace_id", table_name="gmail_templates")
    op.drop_table("gmail_templates")
