"""Replace plaintext access codes with irreversible SHA-256 digests.

Existing codes are migrated in place. New high-entropy codes are returned only
once by the issue endpoint; the tenant database stores only their digest.
"""
import hashlib

from alembic import op
import sqlalchemy as sa

revision = "0011_access_credential_hash_only"
down_revision = "0010_maintenance_work_orders"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "access_credentials",
        sa.Column("credential_hash", sa.String(length=64), nullable=True),
    )
    bind = op.get_bind()
    rows = bind.execute(
        sa.text("SELECT id, credential_code FROM access_credentials")
    ).fetchall()
    for row in rows:
        digest = hashlib.sha256(row.credential_code.encode("utf-8")).hexdigest()
        bind.execute(
            sa.text(
                "UPDATE access_credentials SET credential_hash = :digest WHERE id = :id"
            ),
            {"digest": digest, "id": row.id},
        )

    op.alter_column("access_credentials", "credential_hash", nullable=False)
    op.create_unique_constraint(
        "uq_access_credentials_hash", "access_credentials", ["credential_hash"]
    )
    op.drop_constraint(
        "uq_access_credentials_code", "access_credentials", type_="unique"
    )
    op.drop_column("access_credentials", "credential_code")


def downgrade():
    raise RuntimeError(
        "0011_access_credential_hash_only is intentionally irreversible: "
        "plaintext access codes cannot be reconstructed from their hashes. "
        "Restore from a pre-migration backup only if a rollback is approved."
    )
