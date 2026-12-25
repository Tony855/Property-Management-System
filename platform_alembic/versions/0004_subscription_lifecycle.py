"""Track grace-period start for deterministic subscription suspension."""
from alembic import op
import sqlalchemy as sa

revision = "0004_subscription_lifecycle"
down_revision = "0003_platform_saas_billing"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "platform_subscriptions",
        sa.Column("grace_started_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade():
    op.drop_column("platform_subscriptions", "grace_started_at")
