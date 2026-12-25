"""Platform control-plane models, stored separately from tenant business data."""
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean, CheckConstraint, Column, DateTime, ForeignKey, Index, String,
    UniqueConstraint,
)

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
    updated_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc),
                         onupdate=lambda: datetime.now(timezone.utc))


class PlatformUser(PlatformBase):
    __tablename__ = "platform_users"
    __table_args__ = (UniqueConstraint("username", name="uq_platform_users_username"),)
    id = Column(String(36), primary_key=True)
    username = Column(String(254), nullable=False)
    password_hash = Column(String(255), nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)
    is_platform_super_admin = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class PlatformMembership(PlatformBase):
    __tablename__ = "platform_memberships"
    __table_args__ = (
        CheckConstraint(
            "role IN ('TENANT_OWNER', 'TENANT_ADMIN', 'PROPERTY_MANAGER', 'STAFF', 'VIEWER')",
            name="ck_platform_memberships_role",
        ),
        UniqueConstraint("user_id", "tenant_id", name="uq_platform_memberships_user_tenant"),
        Index("ix_platform_memberships_tenant", "tenant_id"),
    )
    id = Column(String(36), primary_key=True)
    user_id = Column(String(36), ForeignKey("platform_users.id", ondelete="CASCADE"), nullable=False)
    tenant_id = Column(String(36), ForeignKey("platform_tenants.id", ondelete="CASCADE"), nullable=False)
    role = Column(String(32), nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
