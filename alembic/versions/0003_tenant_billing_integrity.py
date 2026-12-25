"""Add tenant billing idempotency and confirmed broadband activation."""
from alembic import op
import sqlalchemy as sa

revision = "0003_tenant_billing_integrity"
down_revision = "0002_organization_access_control"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("invoices", sa.Column("broadband_subscription_id", sa.String(32), nullable=True))
    op.add_column("invoices", sa.Column("broadband_service_months", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_invoices_broadband_subscription", "invoices", "broadband_subscriptions",
        ["broadband_subscription_id"], ["id"], ondelete="RESTRICT",
    )
    op.create_check_constraint(
        "ck_invoice_broadband_service_months", "invoices",
        "broadband_service_months IS NULL OR broadband_service_months > 0",
    )
    op.create_index(
        "uq_payments_usdt_tx_hash", "payments", ["usdt_tx_hash"], unique=True,
        postgresql_where=sa.text("usdt_tx_hash IS NOT NULL AND usdt_tx_hash <> ''"),
    )
    op.create_unique_constraint(
        "uq_headcount_billing_org_period", "headcount_billing_records",
        ["organization_id", "period"],
    )
    op.create_check_constraint(
        "ck_invoices_nonnegative_amounts", "invoices",
        "amount_usd >= 0 AND paid_amount_usd >= 0 AND paid_amount_usd <= amount_usd",
    )
    op.create_check_constraint("ck_payments_positive_amount", "payments", "amount_usd > 0")


def downgrade():
    op.drop_constraint("ck_payments_positive_amount", "payments", type_="check")
    op.drop_constraint("ck_invoices_nonnegative_amounts", "invoices", type_="check")
    op.drop_constraint("uq_headcount_billing_org_period", "headcount_billing_records", type_="unique")
    op.drop_index("uq_payments_usdt_tx_hash", table_name="payments")
    op.drop_constraint("ck_invoice_broadband_service_months", "invoices", type_="check")
    op.drop_constraint("fk_invoices_broadband_subscription", "invoices", type_="foreignkey")
    op.drop_column("invoices", "broadband_service_months")
    op.drop_column("invoices", "broadband_subscription_id")
