"""Add immutable, audited payment reversal and invoice adjustment ledgers."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0007_finance_adjustments"
down_revision = "0006_broadband_pending_renewal"
branch_labels = None
depends_on = None


def upgrade():
    postgresql.ENUM("CREDIT", "DEBIT", name="financeadjustmenttype").create(
        op.get_bind(), checkfirst=True
    )
    adjustment_type = postgresql.ENUM(
        "CREDIT", "DEBIT", name="financeadjustmenttype", create_type=False
    )
    op.create_table(
        "payment_reversals",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("payment_id", sa.String(32), sa.ForeignKey("payments.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("invoice_id", sa.String(32), sa.ForeignKey("invoices.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("amount_usd", sa.Numeric(12, 2), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("actor_id", sa.String(128), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("amount_usd > 0", name="ck_payment_reversals_positive_amount"),
    )
    op.create_index("ix_payment_reversals_payment_id", "payment_reversals", ["payment_id"])
    op.create_index("ix_payment_reversals_invoice_id", "payment_reversals", ["invoice_id"])
    op.create_table(
        "invoice_adjustments",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("invoice_id", sa.String(32), sa.ForeignKey("invoices.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("adjustment_type", adjustment_type, nullable=False),
        sa.Column("amount_usd", sa.Numeric(12, 2), nullable=False),
        sa.Column("previous_amount_usd", sa.Numeric(12, 2), nullable=False),
        sa.Column("new_amount_usd", sa.Numeric(12, 2), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("actor_id", sa.String(128), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("amount_usd > 0", name="ck_invoice_adjustments_positive_amount"),
        sa.CheckConstraint("previous_amount_usd >= 0 AND new_amount_usd >= 0", name="ck_invoice_adjustments_nonnegative_totals"),
    )
    op.create_index("ix_invoice_adjustments_invoice_id", "invoice_adjustments", ["invoice_id"])
    op.execute("""
        CREATE FUNCTION prevent_finance_ledger_mutation() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'finance audit ledger rows are immutable';
        END;
        $$ LANGUAGE plpgsql
    """)
    for table in ("payment_reversals", "invoice_adjustments"):
        op.execute(f"""
            CREATE TRIGGER trg_{table}_immutable
            BEFORE UPDATE OR DELETE ON {table}
            FOR EACH ROW EXECUTE FUNCTION prevent_finance_ledger_mutation()
        """)


def downgrade():
    for table in ("payment_reversals", "invoice_adjustments"):
        op.execute(f"DROP TRIGGER IF EXISTS trg_{table}_immutable ON {table}")
    op.execute("DROP FUNCTION IF EXISTS prevent_finance_ledger_mutation()")
    op.drop_index("ix_invoice_adjustments_invoice_id", table_name="invoice_adjustments")
    op.drop_table("invoice_adjustments")
    op.drop_index("ix_payment_reversals_invoice_id", table_name="payment_reversals")
    op.drop_index("ix_payment_reversals_payment_id", table_name="payment_reversals")
    op.drop_table("payment_reversals")
    postgresql.ENUM(name="financeadjustmenttype").drop(op.get_bind(), checkfirst=True)
