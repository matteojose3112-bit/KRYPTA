"""Link support tickets and quotes to first-class customer records."""
from alembic import op
import sqlalchemy as sa

revision = "20261209_0016"
down_revision = "20261209_0015"
branch_labels = None
depends_on = None

def upgrade() -> None:
    for table in ("tickets", "quotes"):
        with op.batch_alter_table(table) as batch_op:
            batch_op.add_column(sa.Column("company_id", sa.Uuid(), nullable=True))
            batch_op.add_column(sa.Column("contact_id", sa.Uuid(), nullable=True))
            batch_op.create_foreign_key(f"fk_{table}_company_id_companies", "companies", ["company_id"], ["id"], ondelete="SET NULL")
            batch_op.create_foreign_key(f"fk_{table}_contact_id_contacts", "contacts", ["contact_id"], ["id"], ondelete="SET NULL")
            batch_op.create_index(f"ix_{table}_company_id", ["company_id"])
            batch_op.create_index(f"ix_{table}_contact_id", ["contact_id"])

def downgrade() -> None:
    for table in ("quotes", "tickets"):
        with op.batch_alter_table(table) as batch_op:
            batch_op.drop_index(f"ix_{table}_contact_id")
            batch_op.drop_index(f"ix_{table}_company_id")
            batch_op.drop_constraint(f"fk_{table}_contact_id_contacts", type_="foreignkey")
            batch_op.drop_constraint(f"fk_{table}_company_id_companies", type_="foreignkey")
            batch_op.drop_column("contact_id")
            batch_op.drop_column("company_id")
