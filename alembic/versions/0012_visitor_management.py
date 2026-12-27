"""Create tenant-local visitor passes and immutable visit events."""
from alembic import op
import sqlalchemy as sa

revision = "0012_visitor_management"
down_revision = "0011_access_credential_hash_only"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "visitor_passes",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("organization_id", sa.String(32), sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("room_id", sa.String(32), sa.ForeignKey("rooms.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("host_person_id", sa.String(32), sa.ForeignKey("persons.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("visitor_name", sa.String(120), nullable=False),
        sa.Column("visitor_phone", sa.String(40), nullable=True),
        sa.Column("purpose", sa.String(500), nullable=False),
        sa.Column("expected_start_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expected_end_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="PENDING"),
        sa.Column("created_by", sa.String(36), nullable=False),
        sa.Column("approved_by", sa.String(36), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("checked_in_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("checked_out_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('PENDING', 'APPROVED', 'REJECTED', 'CANCELLED', 'CHECKED_IN', 'CHECKED_OUT')", name="ck_visitor_pass_status"),
        sa.CheckConstraint("expected_end_at > expected_start_at", name="ck_visitor_pass_time_range"),
        sa.CheckConstraint("length(trim(visitor_name)) >= 2", name="ck_visitor_pass_name"),
    )
    op.create_index("ix_visitor_passes_org_status_start", "visitor_passes", ["organization_id", "status", "expected_start_at"])
    op.create_index("ix_visitor_passes_room_start", "visitor_passes", ["room_id", "expected_start_at"])

    op.create_table(
        "visitor_pass_events",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("visitor_pass_id", sa.String(32), sa.ForeignKey("visitor_passes.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("actor_user_id", sa.String(36), nullable=False),
        sa.Column("event_type", sa.String(24), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("event_type IN ('CREATED', 'APPROVED', 'REJECTED', 'CANCELLED', 'CHECKED_IN', 'CHECKED_OUT')", name="ck_visitor_pass_event_type"),
    )
    op.create_index("ix_visitor_pass_events_pass_time", "visitor_pass_events", ["visitor_pass_id", "created_at"])

    op.execute("""
        CREATE FUNCTION prevent_visitor_pass_event_mutation() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'visitor pass events are immutable';
        END;
        $$ LANGUAGE plpgsql
    """)
    op.execute("""
        CREATE TRIGGER trg_visitor_pass_events_immutable
        BEFORE UPDATE OR DELETE ON visitor_pass_events
        FOR EACH ROW EXECUTE FUNCTION prevent_visitor_pass_event_mutation()
    """)


def downgrade():
    op.execute("DROP TRIGGER IF EXISTS trg_visitor_pass_events_immutable ON visitor_pass_events")
    op.execute("DROP FUNCTION IF EXISTS prevent_visitor_pass_event_mutation()")
    op.drop_index("ix_visitor_pass_events_pass_time", table_name="visitor_pass_events")
    op.drop_table("visitor_pass_events")
    op.drop_index("ix_visitor_passes_room_start", table_name="visitor_passes")
    op.drop_index("ix_visitor_passes_org_status_start", table_name="visitor_passes")
    op.drop_table("visitor_passes")
