"""Link tickets and quotes to first-class customer records."""
from alembic import op
import sqlalchemy as sa

revision = "20261209_0015"
down_revision = "20261209_0014"
branch_labels = None
depends_on = None

def upgrade() -> None:
    for table in ("tickets", "quotes"):
        op.add_column(table, sa.Column("company_id", sa.Uuid(), sa.ForeignKey("companies.id", ondelete="SET NULL"), nullable=True))
        op.add_column(table, sa.Column("contact_id", sa.Uuid(), sa.ForeignKey("contacts.id", ondelete="SET NULL"), nullable=True))
        op.create_index(f"ix_{table}_company_id", table, ["company_id"])
        op.create_index(f"ix_{table}_contact_id", table, ["contact_id"])

def downgrade() -> None:
    for table in ("quotes", "tickets"):
        op.drop_index(f"ix_{table}_contact_id", table_name=table)
        op.drop_index(f"ix_{table}_company_id", table_name=table)
        op.drop_column(table, "contact_id")
        op.drop_column(table, "company_id")
