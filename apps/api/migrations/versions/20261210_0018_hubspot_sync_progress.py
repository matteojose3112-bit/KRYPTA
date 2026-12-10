"""Track per-object HubSpot import progress."""
from alembic import op
import sqlalchemy as sa

revision = "20261210_0018"
down_revision = "20261210_0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("integration_sync_runs") as batch_op:
        batch_op.add_column(sa.Column("contacts_imported", sa.Integer(), nullable=False, server_default="0"))
        batch_op.add_column(sa.Column("deals_imported", sa.Integer(), nullable=False, server_default="0"))
        batch_op.add_column(sa.Column("current_object", sa.String(length=30), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("integration_sync_runs") as batch_op:
        batch_op.drop_column("current_object")
        batch_op.drop_column("deals_imported")
        batch_op.drop_column("contacts_imported")
