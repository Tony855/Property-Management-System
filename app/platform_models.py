"""Platform control-plane models, stored separately from tenant business data."""
from datetime import datetime, timezone

from sqlalchemy import CheckConstraint, Column, DateTime, String, UniqueConstraint, Index

from app.platform_database import PlatformBase


class PlatformTenant(PlatformBase):
    __tablename__ = "platform_tenants"
    __table_args__ = (
        Index("ix_platform_tenants_status", "status"),
        UniqueConstraint("slug", name="uq_platform_tenants_slug"),
        UniqueConstraint("database_name", name="uq_platform_tenants_database_name"),
        UniqueConstraint("database_role", name="uq_platform_tenants_database_role"),
        CheckConstraint(
            "status IN ('PROVISIONING', 'PENDING_MIGRATION', 'ACTIVE', 'FAILED', 'SUSPENDED')",
            name="ck_platform_tenants_status",
        ),
    )

    id = Column(String(36), primary_key=True)
    slug = Column(String(63), nullable=False)
    display_name = Column(String(200), nullable=False)
    database_name = Column(String(63), nullable=False)
    database_role = Column(String(63), nullable=False)
    status = Column(String(24), nullable=False, default="PROVISIONING")
    schema_revision = Column(String(64), nullable=True)
    last_error = Column(String(500), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime(timezone=True), nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
