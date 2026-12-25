"""Add tenant-bound device registry in the platform control database."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0005_platform_device_registry"
down_revision = "0004_subscription_lifecycle"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "platform_devices",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36),
                  sa.ForeignKey("platform_tenants.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("device_uid", sa.String(length=128), nullable=False),
        sa.Column("device_type", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="ACTIVE"),
        sa.Column("properties", postgresql.JSONB(astext_type=sa.Text()), nullable=False,
                  server_default=sa.text("'{}'::jsonb")),
        sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.UniqueConstraint("device_uid", name="uq_platform_devices_device_uid"),
        sa.CheckConstraint(
            "status IN ('ACTIVE', 'INACTIVE', 'UNBOUND')",
            name="ck_platform_devices_status",
        ),
    )
    op.create_index(
        "ix_platform_devices_tenant_status",
        "platform_devices", ["tenant_id", "status"], unique=False,
    )


def downgrade():
    op.drop_index("ix_platform_devices_tenant_status", table_name="platform_devices")
    op.drop_table("platform_devices")
