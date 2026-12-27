"""Create tenant-local parking spaces, vehicles, permits and billing sessions."""
from alembic import op
import sqlalchemy as sa

revision = "0013_parking_management"
down_revision = "0012_visitor_management"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "parking_spaces",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("organization_id", sa.String(32), sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("space_code", sa.String(40), nullable=False),
        sa.Column("location", sa.String(160), nullable=True),
        sa.Column("hourly_rate_usd", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("status", sa.String(20), nullable=False, server_default="AVAILABLE"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", "space_code", name="uq_parking_space_org_code"),
        sa.CheckConstraint("status IN ('AVAILABLE', 'OCCUPIED', 'MAINTENANCE', 'INACTIVE')", name="ck_parking_space_status"),
        sa.CheckConstraint("hourly_rate_usd >= 0", name="ck_parking_space_hourly_rate"),
    )
    op.create_index("ix_parking_spaces_org_status", "parking_spaces", ["organization_id", "status"])

    op.create_table(
        "vehicles",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("organization_id", sa.String(32), sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("person_id", sa.String(32), sa.ForeignKey("persons.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("plate_number", sa.String(32), nullable=False),
        sa.Column("vehicle_type", sa.String(16), nullable=False, server_default="CAR"),
        sa.Column("make_model", sa.String(120), nullable=True),
        sa.Column("color", sa.String(40), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", "plate_number", name="uq_vehicle_org_plate"),
        sa.CheckConstraint("vehicle_type IN ('CAR', 'MOTORCYCLE', 'TRUCK', 'OTHER')", name="ck_vehicle_type"),
    )
    op.create_index("ix_vehicles_org_active", "vehicles", ["organization_id", "is_active"])

    op.create_table(
        "parking_permits",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("organization_id", sa.String(32), sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("vehicle_id", sa.String(32), sa.ForeignKey("vehicles.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("space_id", sa.String(32), sa.ForeignKey("parking_spaces.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("valid_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("valid_to", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(16), nullable=False, server_default="ACTIVE"),
        sa.Column("created_by", sa.String(36), nullable=False),
        sa.Column("revoked_by", sa.String(36), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('ACTIVE', 'REVOKED')", name="ck_parking_permit_status"),
        sa.CheckConstraint("valid_to IS NULL OR valid_to >= valid_from", name="ck_parking_permit_dates"),
    )
    op.create_index("ix_parking_permits_vehicle_status", "parking_permits", ["vehicle_id", "status"])
    op.create_index(
        "uq_parking_active_permit_vehicle", "parking_permits", ["vehicle_id"],
        unique=True, postgresql_where=sa.text("status = 'ACTIVE'"),
    )

    op.create_table(
        "parking_sessions",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("organization_id", sa.String(32), sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("vehicle_id", sa.String(32), sa.ForeignKey("vehicles.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("space_id", sa.String(32), sa.ForeignKey("parking_spaces.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("permit_id", sa.String(32), sa.ForeignKey("parking_permits.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("invoice_id", sa.String(32), sa.ForeignKey("invoices.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("entry_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("exit_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("hourly_rate_snapshot_usd", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("billable_hours", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("fee_amount_usd", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("status", sa.String(20), nullable=False, server_default="IN_PARKING"),
        sa.Column("checked_in_by", sa.String(36), nullable=False),
        sa.Column("checked_out_by", sa.String(36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('IN_PARKING', 'COMPLETED')", name="ck_parking_session_status"),
        sa.CheckConstraint("exit_at IS NULL OR exit_at >= entry_at", name="ck_parking_session_times"),
        sa.CheckConstraint("fee_amount_usd >= 0 AND hourly_rate_snapshot_usd >= 0 AND billable_hours >= 0", name="ck_parking_session_fee"),
    )
    op.create_index(
        "uq_parking_active_vehicle_session", "parking_sessions", ["vehicle_id"],
        unique=True, postgresql_where=sa.text("status = 'IN_PARKING'"),
    )
    op.create_index(
        "uq_parking_active_space_session", "parking_sessions", ["space_id"],
        unique=True, postgresql_where=sa.text("status = 'IN_PARKING'"),
    )
    op.create_index("ix_parking_sessions_org_status_entry", "parking_sessions", ["organization_id", "status", "entry_at"])

    op.create_table(
        "parking_session_events",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("session_id", sa.String(32), sa.ForeignKey("parking_sessions.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("actor_user_id", sa.String(36), nullable=False),
        sa.Column("event_type", sa.String(16), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("event_type IN ('ENTRY', 'EXIT')", name="ck_parking_session_event_type"),
    )
    op.create_index("ix_parking_session_events_session_time", "parking_session_events", ["session_id", "created_at"])

    op.execute("""
        CREATE FUNCTION prevent_parking_session_event_mutation() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'parking session events are immutable';
        END;
        $$ LANGUAGE plpgsql
    """)
    op.execute("""
        CREATE TRIGGER trg_parking_session_events_immutable
        BEFORE UPDATE OR DELETE ON parking_session_events
        FOR EACH ROW EXECUTE FUNCTION prevent_parking_session_event_mutation()
    """)


def downgrade():
    op.execute("DROP TRIGGER IF EXISTS trg_parking_session_events_immutable ON parking_session_events")
    op.execute("DROP FUNCTION IF EXISTS prevent_parking_session_event_mutation()")
    op.drop_index("ix_parking_session_events_session_time", table_name="parking_session_events")
    op.drop_table("parking_session_events")
    op.drop_index("ix_parking_sessions_org_status_entry", table_name="parking_sessions")
    op.drop_index("uq_parking_active_space_session", table_name="parking_sessions")
    op.drop_index("uq_parking_active_vehicle_session", table_name="parking_sessions")
    op.drop_table("parking_sessions")
    op.drop_index("uq_parking_active_permit_vehicle", table_name="parking_permits")
    op.drop_index("ix_parking_permits_vehicle_status", table_name="parking_permits")
    op.drop_table("parking_permits")
    op.drop_index("ix_vehicles_org_active", table_name="vehicles")
    op.drop_table("vehicles")
    op.drop_index("ix_parking_spaces_org_status", table_name="parking_spaces")
    op.drop_table("parking_spaces")
