"""Add users, workspaces, memberships, scoped CRM, activity and deals."""
import uuid
from alembic import op
import sqlalchemy as sa

revision = "20261208_0002"
down_revision = "20261208_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column("full_name", sa.String(120), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_table(
        "workspaces",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("slug", sa.String(140), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_workspaces_slug", "workspaces", ["slug"], unique=True)
    op.create_table(
        "memberships",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role", sa.String(20), nullable=False, server_default="member"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("user_id", "workspace_id", name="uq_membership_user_workspace"),
    )
    op.create_index("ix_memberships_user_id", "memberships", ["user_id"])
    op.create_index("ix_memberships_workspace_id", "memberships", ["workspace_id"])

    op.add_column("leads", sa.Column("workspace_id", sa.Uuid(), nullable=True))
    op.add_column("leads", sa.Column("created_by_user_id", sa.Uuid(), nullable=True))
    op.add_column("leads", sa.Column("assigned_to_user_id", sa.Uuid(), nullable=True))
    bind = op.get_bind()
    count = bind.execute(sa.text("SELECT COUNT(*) FROM leads")).scalar_one()
    if count:
        legacy_user_id, legacy_workspace_id = uuid.uuid4(), uuid.uuid4()
        bind.execute(sa.text(
            "INSERT INTO users (id,email,full_name,password_hash,is_active) "
            "VALUES (:id,:email,:name,:password_hash,:active)"
        ), {"id": str(legacy_user_id), "email": "legacy-import@krypta.invalid",
            "name": "Legacy import", "password_hash": "disabled-no-login", "active": False})
        bind.execute(sa.text(
            "INSERT INTO workspaces (id,name,slug) VALUES (:id,:name,:slug)"
        ), {"id": str(legacy_workspace_id), "name": "Legacy imported leads", "slug": "legacy-import"})
        bind.execute(sa.text(
            "INSERT INTO memberships (id,user_id,workspace_id,role) VALUES (:id,:user_id,:workspace_id,:role)"
        ), {"id": str(uuid.uuid4()), "user_id": str(legacy_user_id),
            "workspace_id": str(legacy_workspace_id), "role": "owner"})
        bind.execute(sa.text(
            "UPDATE leads SET workspace_id=:workspace_id, created_by_user_id=:user_id"
        ), {"workspace_id": str(legacy_workspace_id), "user_id": str(legacy_user_id)})

    with op.batch_alter_table("leads") as batch:
        batch.alter_column("workspace_id", existing_type=sa.Uuid(), nullable=False)
        batch.create_foreign_key("fk_leads_workspace_id_workspaces", "workspaces", ["workspace_id"], ["id"], ondelete="CASCADE")
        batch.create_foreign_key("fk_leads_created_by_user_id_users", "users", ["created_by_user_id"], ["id"], ondelete="SET NULL")
        batch.create_foreign_key("fk_leads_assigned_to_user_id_users", "users", ["assigned_to_user_id"], ["id"], ondelete="SET NULL")
    op.create_index("ix_leads_workspace_id", "leads", ["workspace_id"])

    op.create_table(
        "pipeline_stages",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(60), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("probability", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_won", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_lost", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.UniqueConstraint("workspace_id", "name", name="uq_stage_workspace_name"),
    )
    op.create_index("ix_pipeline_stages_workspace_id", "pipeline_stages", ["workspace_id"])
    workspaces = bind.execute(sa.text("SELECT id FROM workspaces")).fetchall()
    stage_names = [("Qualification",0,10,False,False),("Discovery",1,25,False,False),
                   ("Proposal",2,60,False,False),("Negotiation",3,85,False,False),
                   ("Won",4,100,True,False),("Lost",5,0,False,True)]
    for (workspace_id,) in workspaces:
        for name, position, probability, won, lost in stage_names:
            bind.execute(sa.text(
                "INSERT INTO pipeline_stages (id,workspace_id,name,position,probability,is_won,is_lost) "
                "VALUES (:id,:workspace_id,:name,:position,:probability,:won,:lost)"
            ), {"id": str(uuid.uuid4()), "workspace_id": str(workspace_id), "name": name,
                "position": position, "probability": probability, "won": won, "lost": lost})

    op.create_table(
        "deals",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("lead_id", sa.Uuid(), sa.ForeignKey("leads.id", ondelete="SET NULL"), nullable=True),
        sa.Column("stage_id", sa.Uuid(), sa.ForeignKey("pipeline_stages.id"), nullable=False),
        sa.Column("owner_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_by_user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("title", sa.String(180), nullable=False),
        sa.Column("amount", sa.Numeric(14,2), nullable=False, server_default="0"),
        sa.Column("currency", sa.String(3), nullable=False, server_default="USD"),
        sa.Column("expected_close_date", sa.Date(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_deals_workspace_id", "deals", ["workspace_id"])
    op.create_index("ix_deals_lead_id", "deals", ["lead_id"])
    op.create_index("ix_deals_stage_id", "deals", ["stage_id"])

    op.create_table(
        "activities",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("entity_type", sa.String(30), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("action", sa.String(40), nullable=False),
        sa.Column("summary", sa.String(240), nullable=False),
        sa.Column("details", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_activities_workspace_id", "activities", ["workspace_id"])
    op.create_index("ix_activities_entity_id", "activities", ["entity_id"])


def downgrade() -> None:
    op.drop_index("ix_activities_entity_id", table_name="activities")
    op.drop_index("ix_activities_workspace_id", table_name="activities")
    op.drop_table("activities")
    op.drop_index("ix_deals_stage_id", table_name="deals")
    op.drop_index("ix_deals_lead_id", table_name="deals")
    op.drop_index("ix_deals_workspace_id", table_name="deals")
    op.drop_table("deals")
    op.drop_index("ix_pipeline_stages_workspace_id", table_name="pipeline_stages")
    op.drop_table("pipeline_stages")
    op.drop_index("ix_leads_workspace_id", table_name="leads")
    with op.batch_alter_table("leads") as batch:
        batch.drop_constraint("fk_leads_assigned_to_user_id_users", type_="foreignkey")
        batch.drop_constraint("fk_leads_created_by_user_id_users", type_="foreignkey")
        batch.drop_constraint("fk_leads_workspace_id_workspaces", type_="foreignkey")
        batch.drop_column("assigned_to_user_id")
        batch.drop_column("created_by_user_id")
        batch.drop_column("workspace_id")
    op.drop_index("ix_memberships_workspace_id", table_name="memberships")
    op.drop_index("ix_memberships_user_id", table_name="memberships")
    op.drop_table("memberships")
    op.drop_index("ix_workspaces_slug", table_name="workspaces")
    op.drop_table("workspaces")
    op.drop_index("ix_users_email", table_name="users")
    op.drop_table("users")
