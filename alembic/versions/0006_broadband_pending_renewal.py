"""Allow only one pending broadband renewal invoice per subscription."""
from alembic import op
import sqlalchemy as sa

revision = "0006_broadband_pending_renewal"
down_revision = "0005_utility_reading_integrity"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    duplicates = bind.execute(sa.text("""
        SELECT broadband_subscription_id, COUNT(*) AS pending_count
        FROM invoices
        WHERE broadband_subscription_id IS NOT NULL
          AND invoice_type = 'BROADBAND'
          AND status IN ('UNPAID', 'PARTIALLY_PAID')
        GROUP BY broadband_subscription_id
        HAVING COUNT(*) > 1
        LIMIT 20
    """)).mappings().all()
    if duplicates:
        raise RuntimeError(
            "Cannot enforce one pending broadband renewal per subscription; "
            "review and reconcile these invoices manually without deleting "
            f"payment history. Sample={ [dict(row) for row in duplicates] }"
        )

    op.create_index(
        "uq_broadband_one_pending_invoice_per_subscription",
        "invoices",
        ["broadband_subscription_id"],
        unique=True,
        postgresql_where=sa.text(
            "broadband_subscription_id IS NOT NULL "
            "AND invoice_type = 'BROADBAND' "
            "AND status IN ('UNPAID', 'PARTIALLY_PAID')"
        ),
    )


def downgrade():
    op.drop_index(
        "uq_broadband_one_pending_invoice_per_subscription",
        table_name="invoices",
    )
