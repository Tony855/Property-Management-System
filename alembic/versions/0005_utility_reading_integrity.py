"""Enforce one utility reading per meter and calendar date."""
from alembic import op
import sqlalchemy as sa

revision = "0005_utility_reading_integrity"
down_revision = "0004_access_credential_unique_code"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    duplicates = bind.execute(sa.text("""
        SELECT meter_id, reading_date, COUNT(*) AS duplicate_count
        FROM utility_readings
        GROUP BY meter_id, reading_date
        HAVING COUNT(*) > 1
        LIMIT 20
    """)).mappings().all()
    if duplicates:
        sample = [dict(row) for row in duplicates]
        raise RuntimeError(
            "Cannot add utility reading uniqueness: duplicate meter/date rows "
            f"must be reviewed and reconciled manually; sample={sample}"
        )
    op.create_unique_constraint(
        "uq_utility_readings_meter_date",
        "utility_readings",
        ["meter_id", "reading_date"],
    )


def downgrade():
    op.drop_constraint(
        "uq_utility_readings_meter_date",
        "utility_readings",
        type_="unique",
    )
