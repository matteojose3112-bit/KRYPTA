"""Add workspace-scoped quotes and line items."""
from alembic import op
import sqlalchemy as sa

revision = "20261208_0012"
down_revision = "20261208_0011"
branch_labels = None
depends_on = None

def upgrade() -> None:
    op.create_table(
        "quotes",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("lead_id", sa.Uuid(), sa.ForeignKey("leads.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("quote_number", sa.String(40), nullable=False),
        sa.Column("title", sa.String(180), nullable=False),
        sa.Column("customer_name", sa.String(160)),
        sa.Column("customer_email", sa.String(254)),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="draft"),
        sa.Column("valid_until", sa.Date()),
        sa.Column("notes", sa.Text()),
        sa.Column("subtotal", sa.Numeric(14,2), nullable=False, server_default="0"),
        sa.Column("total", sa.Numeric(14,2), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("workspace_id", "quote_number", name="uq_quotes_workspace_number"),
    )
    op.create_index("ix_quotes_workspace_id", "quotes", ["workspace_id"])
    op.create_index("ix_quotes_lead_id", "quotes", ["lead_id"])
    op.create_index("ix_quotes_status", "quotes", ["status"])
    op.create_table(
        "quote_line_items",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("quote_id", sa.Uuid(), sa.ForeignKey("quotes.id", ondelete="CASCADE"), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("description", sa.String(240), nullable=False),
        sa.Column("quantity", sa.Numeric(12,3), nullable=False),
        sa.Column("unit_price", sa.Numeric(14,2), nullable=False),
        sa.Column("line_total", sa.Numeric(14,2), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_index("ix_quote_line_items_quote_id", "quote_line_items", ["quote_id"])
    op.create_index("ix_quote_line_items_workspace_id", "quote_line_items", ["workspace_id"])

def downgrade() -> None:
    op.drop_index("ix_quote_line_items_workspace_id", table_name="quote_line_items")
    op.drop_index("ix_quote_line_items_quote_id", table_name="quote_line_items")
    op.drop_table("quote_line_items")
    op.drop_index("ix_quotes_status", table_name="quotes")
    op.drop_index("ix_quotes_lead_id", table_name="quotes")
    op.drop_index("ix_quotes_workspace_id", table_name="quotes")
    op.drop_table("quotes")
