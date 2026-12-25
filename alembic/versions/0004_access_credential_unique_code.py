"""Enforce unique access credential codes within each tenant database."""
from alembic import op
import sqlalchemy as sa

revision = "0004_access_credential_unique_code"
down_revision = "0003_tenant_billing_integrity"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    duplicates = bind.execute(sa.text(
        "SELECT credential_code, COUNT(*) AS count "
        "FROM access_credentials GROUP BY credential_code HAVING COUNT(*) > 1 LIMIT 1"
    )).first()
    if duplicates:
        raise RuntimeError(
            "Duplicate access credential codes exist; resolve duplicates before applying "
            "0004_access_credential_unique_code."
        )
    op.create_unique_constraint(
        "uq_access_credentials_code", "access_credentials", ["credential_code"]
    )


def downgrade():
    op.drop_constraint(
        "uq_access_credentials_code", "access_credentials", type_="unique"
    )
