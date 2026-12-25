"""Add tenant-local organization access grants and security audit events."""
from alembic import op
import sqlalchemy as sa

revision = "0002_organization_access_control"
down_revision = "0001_initial_postgresql"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "organization_access_grants",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("user_id", sa.String(36), nullable=False),
        sa.Column("organization_id", sa.String(32), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("can_read", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("can_write", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_by", sa.String(36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("user_id", "organization_id", name="uq_org_access_user_org"),
        sa.CheckConstraint("can_read = true OR can_write = true", name="ck_org_access_nonempty"),
    )
    op.create_index("ix_org_access_org", "organization_access_grants", ["organization_id"])
    op.create_index("ix_org_access_user", "organization_access_grants", ["user_id"])
    op.create_table(
        "security_audit_events",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("actor_user_id", sa.String(36), nullable=False),
        sa.Column("action", sa.String(80), nullable=False),
        sa.Column("resource_type", sa.String(80), nullable=False),
        sa.Column("resource_id", sa.String(64), nullable=False),
        sa.Column("outcome", sa.String(24), nullable=False, server_default="SUCCESS"),
        sa.Column("details", sa.String(500)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_security_audit_actor_time", "security_audit_events", ["actor_user_id", "created_at"])
    op.create_index("ix_security_audit_resource", "security_audit_events", ["resource_type", "resource_id"])


def downgrade():
    op.drop_index("ix_security_audit_resource", table_name="security_audit_events")
    op.drop_index("ix_security_audit_actor_time", table_name="security_audit_events")
    op.drop_table("security_audit_events")
    op.drop_index("ix_org_access_user", table_name="organization_access_grants")
    op.drop_index("ix_org_access_org", table_name="organization_access_grants")
    op.drop_table("organization_access_grants")
