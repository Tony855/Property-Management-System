"""Add organization-scoped maintenance work orders and immutable event history."""
from alembic import op
import sqlalchemy as sa

revision = "0010_maintenance_work_orders"
down_revision = "0009_bank_recon"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "maintenance_work_orders",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("organization_id", sa.String(32), sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("room_id", sa.String(32), sa.ForeignKey("rooms.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("reporter_person_id", sa.String(32), sa.ForeignKey("persons.id", ondelete="SET NULL"), nullable=True),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("category", sa.String(40), nullable=False, server_default="GENERAL"),
        sa.Column("priority", sa.String(16), nullable=False, server_default="NORMAL"),
        sa.Column("status", sa.String(24), nullable=False, server_default="SUBMITTED"),
        sa.Column("assigned_user_id", sa.String(36), nullable=True),
        sa.Column("created_by", sa.String(36), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("priority IN ('LOW', 'NORMAL', 'HIGH', 'URGENT')", name="ck_work_order_priority"),
        sa.CheckConstraint("status IN ('SUBMITTED', 'ACCEPTED', 'IN_PROGRESS', 'WAITING_PARTS', 'COMPLETED', 'REJECTED', 'CANCELLED')", name="ck_work_order_status"),
        sa.CheckConstraint("length(trim(title)) >= 3", name="ck_work_order_title"),
    )
    op.create_index("ix_work_orders_org_status_created", "maintenance_work_orders", ["organization_id", "status", "created_at"])
    op.create_index("ix_work_orders_assignee_status", "maintenance_work_orders", ["assigned_user_id", "status"])
    op.create_index("ix_work_orders_room_created", "maintenance_work_orders", ["room_id", "created_at"])

    op.create_table(
        "maintenance_work_order_events",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("work_order_id", sa.String(32), sa.ForeignKey("maintenance_work_orders.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("actor_user_id", sa.String(36), nullable=False),
        sa.Column("event_type", sa.String(24), nullable=False),
        sa.Column("previous_status", sa.String(24), nullable=True),
        sa.Column("new_status", sa.String(24), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("event_type IN ('CREATED', 'ASSIGNED', 'STATUS_CHANGED', 'COMMENT')", name="ck_work_order_event_type"),
    )
    op.create_index("ix_work_order_events_order_time", "maintenance_work_order_events", ["work_order_id", "created_at"])

    op.execute("""
        CREATE FUNCTION prevent_work_order_event_mutation() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'maintenance work order events are immutable';
        END;
        $$ LANGUAGE plpgsql
    """)
    op.execute("""
        CREATE TRIGGER trg_work_order_events_immutable
        BEFORE UPDATE OR DELETE ON maintenance_work_order_events
        FOR EACH ROW EXECUTE FUNCTION prevent_work_order_event_mutation()
    """)


def downgrade():
    op.execute("DROP TRIGGER IF EXISTS trg_work_order_events_immutable ON maintenance_work_order_events")
    op.execute("DROP FUNCTION IF EXISTS prevent_work_order_event_mutation()")
    op.drop_index("ix_work_order_events_order_time", table_name="maintenance_work_order_events")
    op.drop_table("maintenance_work_order_events")
    op.drop_index("ix_work_orders_room_created", table_name="maintenance_work_orders")
    op.drop_index("ix_work_orders_assignee_status", table_name="maintenance_work_orders")
    op.drop_index("ix_work_orders_org_status_created", table_name="maintenance_work_orders")
    op.drop_table("maintenance_work_orders")
