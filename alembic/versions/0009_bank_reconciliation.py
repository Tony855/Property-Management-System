"""Add bank statement import and append-only reconciliation audit."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0009_bank_recon"
down_revision = "0008_dormitory_lifecycle"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "bank_statement_imports",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("organization_id", sa.String(32), sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("source_file_name", sa.String(255), nullable=False),
        sa.Column("file_sha256", sa.String(64), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="USD"),
        sa.Column("row_count", sa.Integer(), nullable=False),
        sa.Column("total_credits_usd", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("total_debits_usd", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("status", sa.String(16), nullable=False, server_default="IMPORTED"),
        sa.Column("imported_by", sa.String(36), nullable=False),
        sa.Column("imported_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", "file_sha256", name="uq_bank_statement_org_hash"),
        sa.CheckConstraint("length(trim(source_file_name)) > 0", name="ck_bank_statement_file_name"),
        sa.CheckConstraint("file_sha256 ~ '^[0-9a-f]{64}
        sa.CheckConstraint("currency = 'USD'", name="ck_bank_statement_currency_usd"),
        sa.CheckConstraint("status IN ('IMPORTED', 'RECONCILING', 'COMPLETED')", name="ck_bank_statement_import_status"),
        sa.CheckConstraint("row_count >= 0", name="ck_bank_statement_row_count"),
    )
    op.create_table(
        "bank_statement_lines",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("import_id", sa.String(32), sa.ForeignKey("bank_statement_imports.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("line_number", sa.Integer(), nullable=False),
        sa.Column("transaction_date", sa.Date(), nullable=False),
        sa.Column("amount_usd", sa.Numeric(12, 2), nullable=False),
        sa.Column("direction", sa.String(8), nullable=False),
        sa.Column("counterparty", sa.String(200), nullable=True),
        sa.Column("reference", sa.String(160), nullable=True),
        sa.Column("description", sa.String(300), nullable=True),
        sa.Column("raw_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("reconciliation_status", sa.String(16), nullable=False, server_default="UNMATCHED"),
        sa.Column("matched_payment_id", sa.String(32), sa.ForeignKey("payments.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("matched_by", sa.String(36), nullable=True),
        sa.Column("matched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("import_id", "line_number", name="uq_bank_statement_line_number"),
        sa.CheckConstraint("amount_usd > 0", name="ck_bank_statement_line_positive_amount"),
        sa.CheckConstraint("direction IN ('CREDIT', 'DEBIT')", name="ck_bank_statement_line_direction"),
        sa.CheckConstraint("reconciliation_status IN ('UNMATCHED', 'SUGGESTED', 'MATCHED', 'IGNORED')", name="ck_bank_statement_line_status"),
    )
    op.create_index("ix_bank_statement_lines_import_status_date", "bank_statement_lines", ["import_id", "reconciliation_status", "transaction_date"])
    op.create_index(
        "uq_bank_statement_matched_payment", "bank_statement_lines", ["matched_payment_id"],
        unique=True, postgresql_where=sa.text("matched_payment_id IS NOT NULL"),
    )
    op.create_table(
        "bank_statement_match_suggestions",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("line_id", sa.String(32), sa.ForeignKey("bank_statement_lines.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("payment_id", sa.String(32), sa.ForeignKey("payments.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("confidence_score", sa.Numeric(5, 2), nullable=False),
        sa.Column("match_reason", sa.String(300), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("line_id", "payment_id", name="uq_bank_statement_suggestion_line_payment"),
        sa.CheckConstraint("confidence_score >= 0 AND confidence_score <= 100", name="ck_bank_statement_suggestion_score"),
        sa.CheckConstraint("length(trim(match_reason)) > 0", name="ck_bank_statement_suggestion_reason"),
    )
    op.create_index("ix_bank_statement_suggestions_line", "bank_statement_match_suggestions", ["line_id"])
    op.create_table(
        "bank_statement_match_decisions",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("line_id", sa.String(32), sa.ForeignKey("bank_statement_lines.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("payment_id", sa.String(32), sa.ForeignKey("payments.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("action", sa.String(16), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("actor_id", sa.String(36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("action IN ('CONFIRMED', 'REJECTED', 'IGNORED')", name="ck_bank_statement_decision_action"),
        sa.CheckConstraint("length(trim(reason)) > 0", name="ck_bank_statement_decision_reason"),
    )
    op.create_index("ix_bank_statement_decisions_line_time", "bank_statement_match_decisions", ["line_id", "created_at"])

    op.execute("""
        CREATE FUNCTION protect_bank_statement_line_source() RETURNS trigger AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'bank statement source lines cannot be deleted';
            END IF;
            IF NEW.import_id IS DISTINCT FROM OLD.import_id
               OR NEW.line_number IS DISTINCT FROM OLD.line_number
               OR NEW.transaction_date IS DISTINCT FROM OLD.transaction_date
               OR NEW.amount_usd IS DISTINCT FROM OLD.amount_usd
               OR NEW.direction IS DISTINCT FROM OLD.direction
               OR NEW.counterparty IS DISTINCT FROM OLD.counterparty
               OR NEW.reference IS DISTINCT FROM OLD.reference
               OR NEW.description IS DISTINCT FROM OLD.description
               OR NEW.raw_payload IS DISTINCT FROM OLD.raw_payload THEN
                RAISE EXCEPTION 'bank statement source fields are immutable';
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql
    """)
    op.execute("""
        CREATE TRIGGER trg_bank_statement_lines_source_immutable
        BEFORE UPDATE OR DELETE ON bank_statement_lines
        FOR EACH ROW EXECUTE FUNCTION protect_bank_statement_line_source()
    """)
    op.execute("""
        CREATE FUNCTION prevent_bank_statement_audit_mutation() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'bank statement reconciliation audit rows are immutable';
        END;
        $$ LANGUAGE plpgsql
    """)
    for table in ("bank_statement_match_suggestions", "bank_statement_match_decisions"):
        op.execute(f"""
            CREATE TRIGGER trg_{table}_immutable
            BEFORE UPDATE OR DELETE ON {table}
            FOR EACH ROW EXECUTE FUNCTION prevent_bank_statement_audit_mutation()
        """)


def downgrade():
    for table in ("bank_statement_match_suggestions", "bank_statement_match_decisions"):
        op.execute(f"DROP TRIGGER IF EXISTS trg_{table}_immutable ON {table}")
    op.execute("DROP TRIGGER IF EXISTS trg_bank_statement_lines_source_immutable ON bank_statement_lines")
    op.execute("DROP FUNCTION IF EXISTS prevent_bank_statement_audit_mutation()")
    op.execute("DROP FUNCTION IF EXISTS protect_bank_statement_line_source()")
    op.drop_index("ix_bank_statement_decisions_line_time", table_name="bank_statement_match_decisions")
    op.drop_table("bank_statement_match_decisions")
    op.drop_index("ix_bank_statement_suggestions_line", table_name="bank_statement_match_suggestions")
    op.drop_table("bank_statement_match_suggestions")
    op.drop_index("uq_bank_statement_matched_payment", table_name="bank_statement_lines")
    op.drop_index("ix_bank_statement_lines_import_status_date", table_name="bank_statement_lines")
    op.drop_table("bank_statement_lines")
    op.drop_table("bank_statement_imports")
", name="ck_bank_statement_sha256"),
        sa.CheckConstraint("currency = 'USD'", name="ck_bank_statement_currency_usd"),
        sa.CheckConstraint("status IN ('IMPORTED', 'RECONCILING', 'COMPLETED')", name="ck_bank_statement_import_status"),
        sa.CheckConstraint("row_count >= 0", name="ck_bank_statement_row_count"),
    )
    op.create_table(
        "bank_statement_lines",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("import_id", sa.String(32), sa.ForeignKey("bank_statement_imports.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("line_number", sa.Integer(), nullable=False),
        sa.Column("transaction_date", sa.Date(), nullable=False),
        sa.Column("amount_usd", sa.Numeric(12, 2), nullable=False),
        sa.Column("direction", sa.String(8), nullable=False),
        sa.Column("counterparty", sa.String(200), nullable=True),
        sa.Column("reference", sa.String(160), nullable=True),
        sa.Column("description", sa.String(300), nullable=True),
        sa.Column("raw_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("reconciliation_status", sa.String(16), nullable=False, server_default="UNMATCHED"),
        sa.Column("matched_payment_id", sa.String(32), sa.ForeignKey("payments.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("matched_by", sa.String(36), nullable=True),
        sa.Column("matched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("import_id", "line_number", name="uq_bank_statement_line_number"),
        sa.CheckConstraint("amount_usd > 0", name="ck_bank_statement_line_positive_amount"),
        sa.CheckConstraint("direction IN ('CREDIT', 'DEBIT')", name="ck_bank_statement_line_direction"),
        sa.CheckConstraint("reconciliation_status IN ('UNMATCHED', 'SUGGESTED', 'MATCHED', 'IGNORED')", name="ck_bank_statement_line_status"),
    )
    op.create_index("ix_bank_statement_lines_import_status_date", "bank_statement_lines", ["import_id", "reconciliation_status", "transaction_date"])
    op.create_index(
        "uq_bank_statement_matched_payment", "bank_statement_lines", ["matched_payment_id"],
        unique=True, postgresql_where=sa.text("matched_payment_id IS NOT NULL"),
    )
    op.create_table(
        "bank_statement_match_suggestions",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("line_id", sa.String(32), sa.ForeignKey("bank_statement_lines.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("payment_id", sa.String(32), sa.ForeignKey("payments.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("confidence_score", sa.Numeric(5, 2), nullable=False),
        sa.Column("match_reason", sa.String(300), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("line_id", "payment_id", name="uq_bank_statement_suggestion_line_payment"),
        sa.CheckConstraint("confidence_score >= 0 AND confidence_score <= 100", name="ck_bank_statement_suggestion_score"),
    )
    op.create_index("ix_bank_statement_suggestions_line", "bank_statement_match_suggestions", ["line_id"])
    op.create_table(
        "bank_statement_match_decisions",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("line_id", sa.String(32), sa.ForeignKey("bank_statement_lines.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("payment_id", sa.String(32), sa.ForeignKey("payments.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("action", sa.String(16), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("actor_id", sa.String(36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("action IN ('CONFIRMED', 'REJECTED', 'IGNORED')", name="ck_bank_statement_decision_action"),
    )
    op.create_index("ix_bank_statement_decisions_line_time", "bank_statement_match_decisions", ["line_id", "created_at"])

    op.execute("""
        CREATE FUNCTION protect_bank_statement_line_source() RETURNS trigger AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'bank statement source lines cannot be deleted';
            END IF;
            IF NEW.import_id IS DISTINCT FROM OLD.import_id
               OR NEW.line_number IS DISTINCT FROM OLD.line_number
               OR NEW.transaction_date IS DISTINCT FROM OLD.transaction_date
               OR NEW.amount_usd IS DISTINCT FROM OLD.amount_usd
               OR NEW.direction IS DISTINCT FROM OLD.direction
               OR NEW.counterparty IS DISTINCT FROM OLD.counterparty
               OR NEW.reference IS DISTINCT FROM OLD.reference
               OR NEW.description IS DISTINCT FROM OLD.description
               OR NEW.raw_payload IS DISTINCT FROM OLD.raw_payload THEN
                RAISE EXCEPTION 'bank statement source fields are immutable';
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql
    """)
    op.execute("""
        CREATE TRIGGER trg_bank_statement_lines_source_immutable
        BEFORE UPDATE OR DELETE ON bank_statement_lines
        FOR EACH ROW EXECUTE FUNCTION protect_bank_statement_line_source()
    """)
    op.execute("""
        CREATE FUNCTION prevent_bank_statement_audit_mutation() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'bank statement reconciliation audit rows are immutable';
        END;
        $$ LANGUAGE plpgsql
    """)
    for table in ("bank_statement_match_suggestions", "bank_statement_match_decisions"):
        op.execute(f"""
            CREATE TRIGGER trg_{table}_immutable
            BEFORE UPDATE OR DELETE ON {table}
            FOR EACH ROW EXECUTE FUNCTION prevent_bank_statement_audit_mutation()
        """)


def downgrade():
    for table in ("bank_statement_match_suggestions", "bank_statement_match_decisions"):
        op.execute(f"DROP TRIGGER IF EXISTS trg_{table}_immutable ON {table}")
    op.execute("DROP TRIGGER IF EXISTS trg_bank_statement_lines_source_immutable ON bank_statement_lines")
    op.execute("DROP FUNCTION IF EXISTS prevent_bank_statement_audit_mutation()")
    op.execute("DROP FUNCTION IF EXISTS protect_bank_statement_line_source()")
    op.drop_index("ix_bank_statement_decisions_line_time", table_name="bank_statement_match_decisions")
    op.drop_table("bank_statement_match_decisions")
    op.drop_index("ix_bank_statement_suggestions_line", table_name="bank_statement_match_suggestions")
    op.drop_table("bank_statement_match_suggestions")
    op.drop_index("uq_bank_statement_matched_payment", table_name="bank_statement_lines")
    op.drop_index("ix_bank_statement_lines_import_status_date", table_name="bank_statement_lines")
    op.drop_table("bank_statement_lines")
    op.drop_table("bank_statement_imports")
