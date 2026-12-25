"""Add platform users and tenant memberships."""
from alembic import op
import sqlalchemy as sa

revision = "0002_platform_identity"
down_revision = "0001_platform_tenant_registry"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "platform_users",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("username", sa.String(254), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("is_platform_super_admin", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("username", name="uq_platform_users_username"),
    )
    op.create_table(
        "platform_memberships",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("platform_users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("platform_tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role", sa.String(32), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "role IN ('TENANT_OWNER', 'TENANT_ADMIN', 'PROPERTY_MANAGER', 'STAFF', 'VIEWER')",
            name="ck_platform_memberships_role",
        ),
        sa.UniqueConstraint("user_id", "tenant_id", name="uq_platform_memberships_user_tenant"),
    )
    op.create_index("ix_platform_memberships_tenant", "platform_memberships", ["tenant_id"])


def downgrade():
    op.drop_index("ix_platform_memberships_tenant", table_name="platform_memberships")
    op.drop_table("platform_memberships")
    op.drop_table("platform_users")
