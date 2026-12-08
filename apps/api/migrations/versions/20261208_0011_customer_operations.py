"""Add workspace-scoped support tickets and ticket comments."""
from alembic import op
import sqlalchemy as sa
revision = "20261208_0011"
down_revision = "20261208_0010"
branch_labels = None
depends_on = None

def upgrade() -> None:
    op.create_table("tickets",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("lead_id", sa.Uuid(), sa.ForeignKey("leads.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("assigned_to_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("subject", sa.String(180), nullable=False), sa.Column("description", sa.Text(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="open"),
        sa.Column("priority", sa.String(16), nullable=False, server_default="normal"),
        sa.Column("customer_name", sa.String(160)), sa.Column("customer_email", sa.String(254)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    for name, column in [("workspace_id","workspace_id"),("lead_id","lead_id"),("assigned_to_user_id","assigned_to_user_id"),("status","status"),("priority","priority")]:
        op.create_index(f"ix_tickets_{name}", "tickets", [column])
    op.create_table("ticket_comments",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("ticket_id", sa.Uuid(), sa.ForeignKey("tickets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("author_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    op.create_index("ix_ticket_comments_workspace_id", "ticket_comments", ["workspace_id"])
    op.create_index("ix_ticket_comments_ticket_id", "ticket_comments", ["ticket_id"])

def downgrade() -> None:
    op.drop_index("ix_ticket_comments_ticket_id", table_name="ticket_comments")
    op.drop_index("ix_ticket_comments_workspace_id", table_name="ticket_comments")
    op.drop_table("ticket_comments")
    for name in ["priority","status","assigned_to_user_id","lead_id","workspace_id"]:
        op.drop_index(f"ix_tickets_{name}", table_name="tickets")
    op.drop_table("tickets")
