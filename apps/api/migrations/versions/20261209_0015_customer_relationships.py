"""Link company and contact records to leads and deals."""
from alembic import op
import sqlalchemy as sa

revision = "20261209_0015"
down_revision = "20261209_0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Batch mode keeps this migration compatible with SQLite's table-rebuild
    # requirements while emitting normal ALTER statements for PostgreSQL.
    with op.batch_alter_table("leads") as batch_op:
        batch_op.add_column(sa.Column("company_id", sa.Uuid(), nullable=True))
        batch_op.add_column(sa.Column("contact_id", sa.Uuid(), nullable=True))
        batch_op.create_foreign_key("fk_leads_company_id_companies", "companies", ["company_id"], ["id"], ondelete="SET NULL")
        batch_op.create_foreign_key("fk_leads_contact_id_contacts", "contacts", ["contact_id"], ["id"], ondelete="SET NULL")
        batch_op.create_index("ix_leads_company_id", ["company_id"])
        batch_op.create_index("ix_leads_contact_id", ["contact_id"])
    with op.batch_alter_table("deals") as batch_op:
        batch_op.add_column(sa.Column("company_id", sa.Uuid(), nullable=True))
        batch_op.add_column(sa.Column("contact_id", sa.Uuid(), nullable=True))
        batch_op.create_foreign_key("fk_deals_company_id_companies", "companies", ["company_id"], ["id"], ondelete="SET NULL")
        batch_op.create_foreign_key("fk_deals_contact_id_contacts", "contacts", ["contact_id"], ["id"], ondelete="SET NULL")
        batch_op.create_index("ix_deals_company_id", ["company_id"])
        batch_op.create_index("ix_deals_contact_id", ["contact_id"])


def downgrade() -> None:
    with op.batch_alter_table("deals") as batch_op:
        batch_op.drop_index("ix_deals_contact_id")
        batch_op.drop_index("ix_deals_company_id")
        batch_op.drop_constraint("fk_deals_contact_id_contacts", type_="foreignkey")
        batch_op.drop_constraint("fk_deals_company_id_companies", type_="foreignkey")
        batch_op.drop_column("contact_id")
        batch_op.drop_column("company_id")
    with op.batch_alter_table("leads") as batch_op:
        batch_op.drop_index("ix_leads_contact_id")
        batch_op.drop_index("ix_leads_company_id")
        batch_op.drop_constraint("fk_leads_contact_id_contacts", type_="foreignkey")
        batch_op.drop_constraint("fk_leads_company_id_companies", type_="foreignkey")
        batch_op.drop_column("contact_id")
        batch_op.drop_column("company_id")
