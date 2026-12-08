"""Add workspace Gmail send history."""
from alembic import op
import sqlalchemy as sa

revision = "20261208_0009"
down_revision = "20261208_0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "gmail_sends",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sent_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("recipient", sa.String(320), nullable=False),
        sa.Column("subject", sa.String(250), nullable=False),
        sa.Column("provider_message_id", sa.String(200), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="sending"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_gmail_sends_workspace_id", "gmail_sends", ["workspace_id"])
    op.create_index("ix_gmail_sends_created_at", "gmail_sends", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_gmail_sends_created_at", table_name="gmail_sends")
    op.drop_index("ix_gmail_sends_workspace_id", table_name="gmail_sends")
    op.drop_table("gmail_sends")
