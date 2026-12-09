"""Add workspace-scoped company and contact management."""
from alembic import op
import sqlalchemy as sa
revision = "20261209_0014"
down_revision = "20261208_0013"
branch_labels = None
depends_on = None

def upgrade() -> None:
    op.create_table("companies",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("name", sa.String(180), nullable=False), sa.Column("domain", sa.String(253)),
        sa.Column("industry", sa.String(100)), sa.Column("website", sa.String(500)), sa.Column("phone", sa.String(40)),
        sa.Column("employee_count", sa.Integer()), sa.Column("notes", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("workspace_id", "name", name="uq_companies_workspace_name"))
    op.create_index("ix_companies_workspace_id", "companies", ["workspace_id"])
    op.create_index("ix_companies_domain", "companies", ["domain"])
    op.create_table("contacts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("company_id", sa.Uuid(), sa.ForeignKey("companies.id", ondelete="SET NULL")),
        sa.Column("created_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("first_name", sa.String(80), nullable=False), sa.Column("last_name", sa.String(80), nullable=False),
        sa.Column("email", sa.String(254), nullable=False), sa.Column("phone", sa.String(40)),
        sa.Column("job_title", sa.String(120)), sa.Column("status", sa.String(16), nullable=False, server_default="active"),
        sa.Column("notes", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("workspace_id", "email", name="uq_contacts_workspace_email"))
    op.create_index("ix_contacts_workspace_id", "contacts", ["workspace_id"])
    op.create_index("ix_contacts_company_id", "contacts", ["company_id"])
    op.create_index("ix_contacts_status", "contacts", ["status"])

def downgrade() -> None:
    op.drop_index("ix_contacts_status", table_name="contacts")
    op.drop_index("ix_contacts_company_id", table_name="contacts")
    op.drop_index("ix_contacts_workspace_id", table_name="contacts")
    op.drop_table("contacts")
    op.drop_index("ix_companies_domain", table_name="companies")
    op.drop_index("ix_companies_workspace_id", table_name="companies")
    op.drop_table("companies")
