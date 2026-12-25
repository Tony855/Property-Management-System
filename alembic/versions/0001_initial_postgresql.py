"""Initial PostgreSQL schema for the retained prototype."""
from alembic import op
import sqlalchemy as sa

revision = "0001_initial_postgresql"
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    org = sa.Enum("RENTAL", "PROPERTY", "COMPANY", "DORMITORY", name="orgtype")
    room = sa.Enum("VACANT", "OCCUPIED", "MAINTENANCE", name="roomstatus")
    person = sa.Enum("TENANT", "EMPLOYEE", "DORM_RESIDENT", "STAFF", name="persontype")
    contract = sa.Enum("ACTIVE", "TERMINATED", "EXPIRED", name="contractstatus")
    meter = sa.Enum("WATER", "ELECTRICITY", name="metertype")
    credential = sa.Enum("ACTIVE", "REVOKED", "EXPIRED", name="credentialstatus")
    action = sa.Enum("GRANTED", "DENIED", name="accessaction")
    inv_type = sa.Enum("RENT", "WATER", "ELECTRICITY", "BROADBAND", "HEADCOUNT", "OTHER", name="invoicetype")
    inv_status = sa.Enum("UNPAID", "PARTIALLY_PAID", "PAID", "VOID", name="invoicestatus")
    payment = sa.Enum("CASH", "USDT", name="paymentmethod")

    op.create_table("organizations",
        sa.Column("id", sa.String(32), primary_key=True), sa.Column("name", sa.String(200), nullable=False),
        sa.Column("org_type", org, nullable=False), sa.Column("address", sa.String(300)),
        sa.Column("contact_name", sa.String(100)), sa.Column("contact_phone", sa.String(50)),
        sa.Column("price_per_person", sa.Numeric(12, 2)), sa.Column("created_at", sa.DateTime()))
    op.create_table("buildings",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("organization_id", sa.String(32), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("name", sa.String(100), nullable=False), sa.Column("code", sa.String(50)))
    op.create_table("persons",
        sa.Column("id", sa.String(32), primary_key=True), sa.Column("name", sa.String(100), nullable=False),
        sa.Column("id_number", sa.String(50)), sa.Column("phone", sa.String(50)),
        sa.Column("person_type", person), sa.Column("organization_id", sa.String(32), sa.ForeignKey("organizations.id")),
        sa.Column("is_active", sa.Boolean()), sa.Column("created_at", sa.DateTime()))
    op.create_table("rooms",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("building_id", sa.String(32), sa.ForeignKey("buildings.id"), nullable=False),
        sa.Column("code", sa.String(50), nullable=False), sa.Column("floor", sa.Integer()),
        sa.Column("area_sqm", sa.Float()), sa.Column("monthly_rent", sa.Numeric(12, 2)),
        sa.Column("status", room), sa.UniqueConstraint("building_id", "code", name="uq_room_building_code"))
    op.create_table("contracts",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("room_id", sa.String(32), sa.ForeignKey("rooms.id"), nullable=False),
        sa.Column("person_id", sa.String(32), sa.ForeignKey("persons.id"), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False), sa.Column("end_date", sa.Date()),
        sa.Column("monthly_rent", sa.Numeric(12, 2)), sa.Column("deposit", sa.Numeric(12, 2)),
        sa.Column("status", contract), sa.Column("created_at", sa.DateTime()))
    op.create_table("access_credentials",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("person_id", sa.String(32), sa.ForeignKey("persons.id"), nullable=False),
        sa.Column("room_id", sa.String(32), sa.ForeignKey("rooms.id"), nullable=False),
        sa.Column("credential_code", sa.String(100), nullable=False), sa.Column("status", credential),
        sa.Column("valid_from", sa.Date()), sa.Column("valid_to", sa.Date()), sa.Column("created_at", sa.DateTime()))
    op.create_table("invoices",
        sa.Column("id", sa.String(32), primary_key=True), sa.Column("invoice_type", inv_type, nullable=False),
        sa.Column("room_id", sa.String(32), sa.ForeignKey("rooms.id")),
        sa.Column("organization_id", sa.String(32), sa.ForeignKey("organizations.id")),
        sa.Column("person_id", sa.String(32), sa.ForeignKey("persons.id")),
        sa.Column("period", sa.String(20)), sa.Column("description", sa.String(300)),
        sa.Column("amount_usd", sa.Numeric(12, 2), nullable=False),
        sa.Column("paid_amount_usd", sa.Numeric(12, 2), nullable=False),
        sa.Column("status", inv_status), sa.Column("due_date", sa.Date()), sa.Column("created_at", sa.DateTime()))
    op.create_table("utility_meters",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("room_id", sa.String(32), sa.ForeignKey("rooms.id"), nullable=False),
        sa.Column("meter_type", meter, nullable=False), sa.Column("meter_no", sa.String(50)),
        sa.Column("unit_price", sa.Numeric(12, 4), nullable=False), sa.Column("last_reading", sa.Numeric(14, 2)))
    op.create_table("broadband_plans",
        sa.Column("id", sa.String(32), primary_key=True), sa.Column("name", sa.String(100), nullable=False),
        sa.Column("bandwidth_mbps", sa.Integer(), nullable=False), sa.Column("monthly_price", sa.Numeric(12, 2), nullable=False))
    op.create_table("broadband_subscriptions",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("room_id", sa.String(32), sa.ForeignKey("rooms.id"), nullable=False),
        sa.Column("plan_id", sa.String(32), sa.ForeignKey("broadband_plans.id"), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False), sa.Column("paid_until", sa.Date(), nullable=False),
        sa.Column("is_active", sa.Boolean()))
    op.create_table("payments",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("invoice_id", sa.String(32), sa.ForeignKey("invoices.id"), nullable=False),
        sa.Column("amount_usd", sa.Numeric(12, 2), nullable=False), sa.Column("method", payment, nullable=False),
        sa.Column("usdt_tx_hash", sa.String(120)), sa.Column("received_by", sa.String(100)),
        sa.Column("note", sa.String(200)), sa.Column("paid_at", sa.DateTime()))
    op.create_table("access_logs",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("credential_id", sa.String(32), sa.ForeignKey("access_credentials.id")),
        sa.Column("room_id", sa.String(32), sa.ForeignKey("rooms.id"), nullable=False),
        sa.Column("person_id", sa.String(32), sa.ForeignKey("persons.id")),
        sa.Column("action", action, nullable=False), sa.Column("note", sa.String(200)),
        sa.Column("occurred_at", sa.DateTime()))
    op.create_table("utility_readings",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("meter_id", sa.String(32), sa.ForeignKey("utility_meters.id"), nullable=False),
        sa.Column("reading_date", sa.Date(), nullable=False), sa.Column("reading_value", sa.Numeric(14, 2), nullable=False),
        sa.Column("consumption", sa.Numeric(14, 2), nullable=False), sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("invoice_id", sa.String(32), sa.ForeignKey("invoices.id")))
    op.create_table("headcount_billing_records",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("organization_id", sa.String(32), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("period", sa.String(20), nullable=False), sa.Column("headcount", sa.Integer(), nullable=False),
        sa.Column("price_per_person", sa.Numeric(12, 2), nullable=False), sa.Column("amount_usd", sa.Numeric(12, 2), nullable=False),
        sa.Column("invoice_id", sa.String(32), sa.ForeignKey("invoices.id")), sa.Column("created_at", sa.DateTime()))

def downgrade():
    for table in ("headcount_billing_records", "utility_readings", "access_logs", "payments",
                  "broadband_subscriptions", "broadband_plans", "utility_meters", "invoices",
                  "access_credentials", "contracts", "rooms", "persons", "buildings", "organizations"):
        op.drop_table(table)
    for name in ("paymentmethod", "invoicestatus", "invoicetype", "accessaction", "credentialstatus",
                 "metertype", "contractstatus", "persontype", "roomstatus", "orgtype"):
        sa.Enum(name=name).drop(op.get_bind(), checkfirst=True)
