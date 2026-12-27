"""Add per-device credentials and heartbeat metadata to the platform registry."""
from alembic import op
import sqlalchemy as sa

revision = "0007_device_credentials"
down_revision = "0006_member_invitations"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("platform_devices", sa.Column("api_key_hash", sa.String(64), nullable=True))
    op.add_column("platform_devices", sa.Column("api_key_version", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("platform_devices", sa.Column("key_rotated_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("platform_devices", sa.Column("key_revoked_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("platform_devices", sa.Column("firmware_version", sa.String(64), nullable=True))
    op.add_column("platform_devices", sa.Column("heartbeat_count", sa.Integer(), nullable=False, server_default="0"))
    op.create_index(
        "uq_platform_devices_api_key_hash", "platform_devices", ["api_key_hash"],
        unique=True, postgresql_where=sa.text("api_key_hash IS NOT NULL"),
    )
    op.create_check_constraint(
        "ck_platform_devices_key_version", "platform_devices", "api_key_version >= 0",
    )
    op.create_check_constraint(
        "ck_platform_devices_heartbeat_count", "platform_devices", "heartbeat_count >= 0",
    )
    op.create_check_constraint(
        "ck_platform_devices_key_hash", "platform_devices",
        "api_key_hash IS NULL OR (length(api_key_hash) = 64 AND api_key_hash !~ '[^0-9a-f]' AND api_key_version > 0 AND key_rotated_at IS NOT NULL AND key_revoked_at IS NULL)",
    )


def downgrade():
    op.drop_constraint("ck_platform_devices_key_hash", "platform_devices", type_="check")
    op.drop_constraint("ck_platform_devices_heartbeat_count", "platform_devices", type_="check")
    op.drop_constraint("ck_platform_devices_key_version", "platform_devices", type_="check")
    op.drop_index("uq_platform_devices_api_key_hash", table_name="platform_devices")
    op.drop_column("platform_devices", "heartbeat_count")
    op.drop_column("platform_devices", "firmware_version")
    op.drop_column("platform_devices", "key_revoked_at")
    op.drop_column("platform_devices", "key_rotated_at")
    op.drop_column("platform_devices", "api_key_version")
    op.drop_column("platform_devices", "api_key_hash")
