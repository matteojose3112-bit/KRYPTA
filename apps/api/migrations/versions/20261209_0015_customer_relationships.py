"""Link company and contact records to leads and deals."""
from alembic import op
import sqlalchemy as sa

revision = "20261209_0015"
down_revision = "20261209_0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("leads", sa.Column("company_id", sa.Uuid(), sa.ForeignKey("companies.id", ondelete="SET NULL"), nullable=True))
    op.add_column("leads", sa.Column("contact_id", sa.Uuid(), sa.ForeignKey("contacts.id", ondelete="SET NULL"), nullable=True))
    op.create_index("ix_leads_company_id", "leads", ["company_id"])
    op.create_index("ix_leads_contact_id", "leads", ["contact_id"])
    op.add_column("deals", sa.Column("company_id", sa.Uuid(), sa.ForeignKey("companies.id", ondelete="SET NULL"), nullable=True))
    op.add_column("deals", sa.Column("contact_id", sa.Uuid(), sa.ForeignKey("contacts.id", ondelete="SET NULL"), nullable=True))
    op.create_index("ix_deals_company_id", "deals", ["company_id"])
    op.create_index("ix_deals_contact_id", "deals", ["contact_id"])


def downgrade() -> None:
    op.drop_index("ix_deals_contact_id", table_name="deals")
    op.drop_index("ix_deals_company_id", table_name="deals")
    op.drop_column("deals", "contact_id")
    op.drop_column("deals", "company_id")
    op.drop_index("ix_leads_contact_id", table_name="leads")
    op.drop_index("ix_leads_company_id", table_name="leads")
    op.drop_column("leads", "contact_id")
    op.drop_column("leads", "company_id")
