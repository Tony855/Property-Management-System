"""Add verified, single-use invitations for existing platform identities."""
from alembic import op
import sqlalchemy as sa

revision = "0006_member_invitations"
down_revision = "0005_platform_device_registry"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "platform_member_invitations",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36),
                  sa.ForeignKey("platform_tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("invited_username", sa.String(length=254), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="PENDING"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by_user_id", sa.String(length=36),
                  sa.ForeignKey("platform_users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("accepted_by_user_id", sa.String(length=36),
                  sa.ForeignKey("platform_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "role IN ('PROPERTY_MANAGER', 'STAFF', 'VIEWER')",
            name="ck_platform_member_invitations_role",
        ),
        sa.CheckConstraint(
            "status IN ('PENDING', 'ACCEPTED', 'REVOKED', 'EXPIRED')",
            name="ck_platform_member_invitations_status",
        ),
        sa.UniqueConstraint("token_hash", name="uq_platform_member_invitations_token_hash"),
    )
    op.create_index(
        "uq_platform_member_invitation_pending_target",
        "platform_member_invitations", ["tenant_id", "invited_username"],
        unique=True, postgresql_where=sa.text("status = 'PENDING'"),
    )
    op.create_index(
        "ix_platform_member_invitations_tenant_status",
        "platform_member_invitations", ["tenant_id", "status"], unique=False,
    )


def downgrade():
    op.drop_index("ix_platform_member_invitations_tenant_status",
                  table_name="platform_member_invitations")
    op.drop_index("uq_platform_member_invitation_pending_target",
                  table_name="platform_member_invitations")
    op.drop_table("platform_member_invitations")
