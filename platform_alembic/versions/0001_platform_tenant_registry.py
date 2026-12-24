"""Create the EPMS platform tenant registry."""
from alembic import op
import sqlalchemy as sa

revision = "0001_platform_tenant_registry"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "platform_tenants",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("slug", sa.String(length=63), nullable=False),
        sa.Column("display_name", sa.String(length=200), nullable=False),
        sa.Column("database_name", sa.String(length=63), nullable=False),
        sa.Column("database_role", sa.String(length=63), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="PROVISIONING"),
        sa.Column("schema_revision", sa.String(length=64), nullable=True),
        sa.Column("last_error", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "status IN ('PROVISIONING', 'PENDING_MIGRATION', 'ACTIVE', 'FAILED', 'SUSPENDED')",
            name="ck_platform_tenants_status",
        ),
        sa.UniqueConstraint("slug", name="uq_platform_tenants_slug"),
        sa.UniqueConstraint("database_name", name="uq_platform_tenants_database_name"),
        sa.UniqueConstraint("database_role", name="uq_platform_tenants_database_role"),
    )
    op.create_index("ix_platform_tenants_status", "platform_tenants", ["status"])


def downgrade():
    op.drop_index("ix_platform_tenants_status", table_name="platform_tenants")
    op.drop_table("platform_tenants")
