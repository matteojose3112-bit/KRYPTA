"""Persist HubSpot field snapshots for conservative import ownership."""
from alembic import op
import sqlalchemy as sa

revision = "20261210_0019"
down_revision = "20261210_0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("hubspot_object_maps", sa.Column("synced_properties", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("hubspot_object_maps", "synced_properties")
