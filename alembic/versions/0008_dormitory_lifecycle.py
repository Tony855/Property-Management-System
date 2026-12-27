"""Add employee organization and dormitory bed lifecycle."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0008_dormitory_lifecycle"
down_revision = "0007_finance_adjustments"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "departments",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("organization_id", sa.String(32), sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("parent_department_id", sa.String(32), sa.ForeignKey("departments.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("code", sa.String(50), nullable=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", "code", name="uq_department_org_code"),
        sa.CheckConstraint("length(trim(name)) > 0", name="ck_department_name_nonempty"),
    )
    op.create_table(
        "employee_profiles",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("person_id", sa.String(32), sa.ForeignKey("persons.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("organization_id", sa.String(32), sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("department_id", sa.String(32), sa.ForeignKey("departments.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("employee_no", sa.String(64), nullable=False),
        sa.Column("employment_status", sa.String(16), nullable=False, server_default="ACTIVE"),
        sa.Column("hired_on", sa.Date(), nullable=False),
        sa.Column("left_on", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("person_id", name="uq_employee_profile_person"),
        sa.UniqueConstraint("organization_id", "employee_no", name="uq_employee_org_number"),
        sa.CheckConstraint("employment_status IN ('ACTIVE', 'ON_LEAVE', 'LEFT')", name="ck_employee_employment_status"),
        sa.CheckConstraint("left_on IS NULL OR left_on >= hired_on", name="ck_employee_left_date"),
    )
    op.create_table(
        "dormitory_organization_links",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("company_organization_id", sa.String(32), sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("dormitory_organization_id", sa.String(32), sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("company_organization_id", "dormitory_organization_id", name="uq_dormitory_company_link"),
        sa.CheckConstraint("company_organization_id <> dormitory_organization_id", name="ck_dormitory_link_distinct_orgs"),
    )
    op.create_table(
        "dormitory_beds",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("room_id", sa.String(32), sa.ForeignKey("rooms.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("bed_code", sa.String(32), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="AVAILABLE"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("room_id", "bed_code", name="uq_dormitory_bed_room_code"),
        sa.CheckConstraint("status IN ('AVAILABLE', 'MAINTENANCE', 'INACTIVE')", name="ck_dormitory_bed_status"),
        sa.CheckConstraint("length(trim(bed_code)) > 0", name="ck_dormitory_bed_code_nonempty"),
    )
    op.create_table(
        "dormitory_stay_requests",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("employee_profile_id", sa.String(32), sa.ForeignKey("employee_profiles.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("dormitory_organization_id", sa.String(32), sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("requested_start_date", sa.Date(), nullable=False),
        sa.Column("expected_end_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(16), nullable=False, server_default="PENDING"),
        sa.Column("request_reason", sa.String(500), nullable=False),
        sa.Column("reviewed_by", sa.String(36), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('PENDING', 'APPROVED', 'REJECTED', 'CANCELLED')", name="ck_dormitory_request_status"),
        sa.CheckConstraint("expected_end_date IS NULL OR expected_end_date >= requested_start_date", name="ck_dormitory_request_dates"),
    )
    op.create_index(
        "uq_dormitory_pending_request_employee",
        "dormitory_stay_requests", ["employee_profile_id"], unique=True,
        postgresql_where=sa.text("status = 'PENDING'"),
    )
    op.create_table(
        "dormitory_bed_assignments",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("bed_id", sa.String(32), sa.ForeignKey("dormitory_beds.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("employee_profile_id", sa.String(32), sa.ForeignKey("employee_profiles.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("stay_request_id", sa.String(32), sa.ForeignKey("dormitory_stay_requests.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("expected_end_date", sa.Date(), nullable=True),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(16), nullable=False, server_default="ACTIVE"),
        sa.Column("assigned_by", sa.String(36), nullable=False),
        sa.Column("ended_by", sa.String(36), nullable=True),
        sa.Column("end_reason", sa.String(500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('ACTIVE', 'ENDED')", name="ck_dormitory_assignment_status"),
        sa.CheckConstraint("expected_end_date IS NULL OR expected_end_date >= start_date", name="ck_dormitory_assignment_expected_dates"),
        sa.CheckConstraint("end_date IS NULL OR end_date >= start_date", name="ck_dormitory_assignment_dates"),
    )
    op.create_index(
        "uq_dormitory_active_bed", "dormitory_bed_assignments", ["bed_id"], unique=True,
        postgresql_where=sa.text("status = 'ACTIVE'"),
    )
    op.create_index(
        "uq_dormitory_active_employee", "dormitory_bed_assignments", ["employee_profile_id"], unique=True,
        postgresql_where=sa.text("status = 'ACTIVE'"),
    )
    op.create_table(
        "dormitory_stay_events",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("assignment_id", sa.String(32), sa.ForeignKey("dormitory_bed_assignments.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("employee_profile_id", sa.String(32), sa.ForeignKey("employee_profiles.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("bed_id", sa.String(32), sa.ForeignKey("dormitory_beds.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("action", sa.String(40), nullable=False),
        sa.Column("actor_id", sa.String(36), nullable=False),
        sa.Column("details", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_dormitory_events_employee_created", "dormitory_stay_events", ["employee_profile_id", "created_at"])
    op.create_index("ix_dormitory_events_bed_created", "dormitory_stay_events", ["bed_id", "created_at"])
    op.execute("""
        CREATE FUNCTION prevent_dormitory_stay_event_mutation() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'dormitory stay event rows are immutable';
        END;
        $$ LANGUAGE plpgsql
    """)
    op.execute("""
        CREATE TRIGGER trg_dormitory_stay_events_immutable
        BEFORE UPDATE OR DELETE ON dormitory_stay_events
        FOR EACH ROW EXECUTE FUNCTION prevent_dormitory_stay_event_mutation()
    """)


def downgrade():
    op.execute("DROP TRIGGER IF EXISTS trg_dormitory_stay_events_immutable ON dormitory_stay_events")
    op.execute("DROP FUNCTION IF EXISTS prevent_dormitory_stay_event_mutation()")
    op.drop_index("ix_dormitory_events_bed_created", table_name="dormitory_stay_events")
    op.drop_index("ix_dormitory_events_employee_created", table_name="dormitory_stay_events")
    op.drop_table("dormitory_stay_events")
    op.drop_index("uq_dormitory_active_employee", table_name="dormitory_bed_assignments")
    op.drop_index("uq_dormitory_active_bed", table_name="dormitory_bed_assignments")
    op.drop_table("dormitory_bed_assignments")
    op.drop_index("uq_dormitory_pending_request_employee", table_name="dormitory_stay_requests")
    op.drop_table("dormitory_stay_requests")
    op.drop_table("dormitory_beds")
    op.drop_table("dormitory_organization_links")
    op.drop_table("employee_profiles")
    op.drop_table("departments")
