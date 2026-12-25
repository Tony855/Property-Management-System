"""Add isolated platform SaaS plans, subscriptions, invoices and payments."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0003_platform_saas_billing"
down_revision = "0002_platform_identity"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "subscription_plans",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("code", sa.String(40), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("monthly_price", sa.Numeric(12, 2), nullable=False),
        sa.Column("annual_discount_percent", sa.Numeric(5, 2), nullable=False, server_default="10"),
        sa.Column("max_units", sa.Integer(), nullable=False),
        sa.Column("max_buildings", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_users", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_devices", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("monthly_price > 0", name="ck_subscription_plans_price_positive"),
        sa.CheckConstraint("annual_discount_percent >= 0 AND annual_discount_percent <= 50", name="ck_subscription_plans_discount"),
        sa.CheckConstraint("max_units > 0 AND max_buildings >= 0 AND max_users >= 0 AND max_devices >= 0", name="ck_subscription_plans_quotas"),
        sa.UniqueConstraint("code", name="uq_subscription_plans_code"),
    )
    op.create_table(
        "platform_subscriptions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("platform_tenants.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("plan_id", sa.String(36), sa.ForeignKey("subscription_plans.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("billing_cycle", sa.String(12), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("current_period_start", sa.Date(), nullable=False),
        sa.Column("current_period_end", sa.Date(), nullable=False),
        sa.Column("grace_days", sa.Integer(), nullable=False, server_default="7"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('TRIAL','ACTIVE','PAST_DUE','GRACE_PERIOD','SUSPENDED','CANCELLED')", name="ck_platform_subscriptions_status"),
        sa.CheckConstraint("billing_cycle IN ('MONTHLY','ANNUAL')", name="ck_platform_subscriptions_cycle"),
        sa.CheckConstraint("grace_days BETWEEN 0 AND 90", name="ck_platform_subscriptions_grace_days"),
        sa.CheckConstraint("current_period_end > current_period_start", name="ck_platform_subscriptions_period"),
    )
    op.create_index("ix_platform_subscriptions_tenant", "platform_subscriptions", ["tenant_id"])
    op.create_index("uq_platform_subscription_live_tenant", "platform_subscriptions", ["tenant_id"],
                    unique=True, postgresql_where=sa.text("status <> 'CANCELLED'"))
    op.create_table(
        "platform_invoices",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("platform_tenants.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("subscription_id", sa.String(36), sa.ForeignKey("platform_subscriptions.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("description", sa.String(240), nullable=False),
        sa.Column("total_amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("amount_paid", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("status", sa.String(16), nullable=False, server_default="OPEN"),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("period_end > period_start", name="ck_platform_invoices_period"),
        sa.CheckConstraint("total_amount > 0 AND amount_paid >= 0 AND amount_paid <= total_amount", name="ck_platform_invoices_amounts"),
        sa.CheckConstraint("status IN ('OPEN','OVERDUE','PAID','VOID')", name="ck_platform_invoices_status"),
        sa.UniqueConstraint("subscription_id", "period_start", "period_end", name="uq_platform_invoice_period"),
    )
    op.create_index("ix_platform_invoices_tenant_status", "platform_invoices", ["tenant_id", "status"])
    op.create_table(
        "platform_payments",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("invoice_id", sa.String(36), sa.ForeignKey("platform_invoices.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("platform_tenants.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("method", sa.String(32), nullable=False),
        sa.Column("reference", sa.String(160), nullable=True),
        sa.Column("idempotency_key", sa.String(128), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="PENDING"),
        sa.Column("created_by", sa.String(36), nullable=False),
        sa.Column("reviewed_by", sa.String(36), nullable=True),
        sa.Column("review_reason", sa.String(500), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("amount > 0", name="ck_platform_payments_amount_positive"),
        sa.CheckConstraint("status IN ('PENDING','APPROVED','REJECTED')", name="ck_platform_payments_status"),
        sa.UniqueConstraint("idempotency_key", name="uq_platform_payments_idempotency"),
    )
    op.create_index("ix_platform_payments_invoice", "platform_payments", ["invoice_id", "status"])
    op.create_table(
        "platform_audit_logs",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("actor_user_id", sa.String(36), nullable=False),
        sa.Column("tenant_id", sa.String(36), nullable=True),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("entity_type", sa.String(32), nullable=False),
        sa.Column("entity_id", sa.String(36), nullable=False),
        sa.Column("previous_state", sa.String(24), nullable=True),
        sa.Column("new_state", sa.String(24), nullable=True),
        sa.Column("details", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_platform_audit_tenant_created", "platform_audit_logs", ["tenant_id", "created_at"])
    op.create_index("ix_platform_audit_entity", "platform_audit_logs", ["entity_type", "entity_id"])
    op.execute("""
        CREATE FUNCTION prevent_platform_audit_mutation() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'platform audit log rows are immutable';
        END;
        $$ LANGUAGE plpgsql
    """)
    op.execute("""
        CREATE TRIGGER platform_audit_logs_immutable
        BEFORE UPDATE OR DELETE ON platform_audit_logs
        FOR EACH ROW EXECUTE FUNCTION prevent_platform_audit_mutation()
    """)


def downgrade():
    op.execute("DROP TRIGGER IF EXISTS platform_audit_logs_immutable ON platform_audit_logs")
    op.execute("DROP FUNCTION IF EXISTS prevent_platform_audit_mutation()")
    op.drop_index("ix_platform_audit_entity", table_name="platform_audit_logs")
    op.drop_index("ix_platform_audit_tenant_created", table_name="platform_audit_logs")
    op.drop_table("platform_audit_logs")
    op.drop_index("ix_platform_payments_invoice", table_name="platform_payments")
    op.drop_table("platform_payments")
    op.drop_index("ix_platform_invoices_tenant_status", table_name="platform_invoices")
    op.drop_table("platform_invoices")
    op.drop_index("uq_platform_subscription_live_tenant", table_name="platform_subscriptions")
    op.drop_index("ix_platform_subscriptions_tenant", table_name="platform_subscriptions")
    op.drop_table("platform_subscriptions")
    op.drop_table("subscription_plans")
