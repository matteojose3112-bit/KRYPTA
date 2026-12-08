"""Persist HubSpot contact and deal pagination cursors."""
from alembic import op
import sqlalchemy as sa

revision = "20261208_0004"
down_revision = "20261208_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("hubspot_connections", sa.Column("contacts_after", sa.String(100), nullable=True))
    op.add_column("hubspot_connections", sa.Column("deals_after", sa.String(100), nullable=True))


def downgrade() -> None:
    op.drop_column("hubspot_connections", "deals_after")
    op.drop_column("hubspot_connections", "contacts_after")
