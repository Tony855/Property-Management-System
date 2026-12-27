"""Platform control-plane models, stored separately from tenant business data."""
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean, CheckConstraint, Column, DateTime, ForeignKey, Index, Integer, String, text,
    UniqueConstraint,
)

from sqlalchemy.dialects.postgresql import JSONB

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


class SubscriptionPlan(PlatformBase):
    __tablename__ = "subscription_plans"
    __table_args__ = (
        UniqueConstraint("code", name="uq_subscription_plans_code"),
        CheckConstraint("monthly_price > 0", name="ck_subscription_plans_price_positive"),
        CheckConstraint("annual_discount_percent >= 0 AND annual_discount_percent <= 50", name="ck_subscription_plans_discount"),
        CheckConstraint("max_units > 0 AND max_buildings >= 0 AND max_users >= 0 AND max_devices >= 0", name="ck_subscription_plans_quotas"),
    )
    id = Column(String(36), primary_key=True)
    code = Column(String(40), nullable=False)
    name = Column(String(100), nullable=False)
    monthly_price = Column(__import__("sqlalchemy").Numeric(12, 2), nullable=False)
    annual_discount_percent = Column(__import__("sqlalchemy").Numeric(5, 2), nullable=False, default=10)
    max_units = Column(__import__("sqlalchemy").Integer, nullable=False)
    max_buildings = Column(__import__("sqlalchemy").Integer, nullable=False, default=0)
    max_users = Column(__import__("sqlalchemy").Integer, nullable=False, default=0)
    max_devices = Column(__import__("sqlalchemy").Integer, nullable=False, default=0)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class PlatformSubscription(PlatformBase):
    __tablename__ = "platform_subscriptions"
    __table_args__ = (
        CheckConstraint("status IN ('TRIAL','ACTIVE','PAST_DUE','GRACE_PERIOD','SUSPENDED','CANCELLED')", name="ck_platform_subscriptions_status"),
        CheckConstraint("billing_cycle IN ('MONTHLY','ANNUAL')", name="ck_platform_subscriptions_cycle"),
        CheckConstraint("grace_days BETWEEN 0 AND 90", name="ck_platform_subscriptions_grace_days"),
        Index("ix_platform_subscriptions_tenant", "tenant_id"),
        Index("uq_platform_subscription_live_tenant", "tenant_id", unique=True, postgresql_where=__import__("sqlalchemy").text("status <> 'CANCELLED'")),
    )
    id = Column(String(36), primary_key=True)
    tenant_id = Column(String(36), ForeignKey("platform_tenants.id", ondelete="RESTRICT"), nullable=False)
    plan_id = Column(String(36), ForeignKey("subscription_plans.id", ondelete="RESTRICT"), nullable=False)
    status = Column(String(24), nullable=False)
    billing_cycle = Column(String(12), nullable=False)
    started_at = Column(DateTime(timezone=True), nullable=False)
    current_period_start = Column(__import__("sqlalchemy").Date, nullable=False)
    current_period_end = Column(__import__("sqlalchemy").Date, nullable=False)
    grace_days = Column(__import__("sqlalchemy").Integer, nullable=False, default=7)
    grace_started_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


class PlatformDevice(PlatformBase):
    """Tenant-bound device identity and lifecycle, kept in the platform control database."""
    __tablename__ = "platform_devices"
    __table_args__ = (
        UniqueConstraint("device_uid", name="uq_platform_devices_device_uid"),
        CheckConstraint("status IN ('ACTIVE', 'INACTIVE', 'UNBOUND')", name="ck_platform_devices_status"),
        CheckConstraint("api_key_version >= 0", name="ck_platform_devices_key_version"),
        CheckConstraint("heartbeat_count >= 0", name="ck_platform_devices_heartbeat_count"),
        CheckConstraint("api_key_hash IS NULL OR (length(api_key_hash) = 64 AND api_key_hash !~ '[^0-9a-f]' AND api_key_version > 0 AND key_rotated_at IS NOT NULL AND key_revoked_at IS NULL)", name="ck_platform_devices_key_hash"),
        Index("ix_platform_devices_tenant_status", "tenant_id", "status"),
        Index("uq_platform_devices_api_key_hash", "api_key_hash", unique=True,
              postgresql_where=text("api_key_hash IS NOT NULL")),
    )
    id = Column(String(36), primary_key=True)
    tenant_id = Column(String(36), ForeignKey("platform_tenants.id", ondelete="RESTRICT"), nullable=False)
    device_uid = Column(String(128), nullable=False)
    device_type = Column(String(40), nullable=False)
    name = Column(String(120), nullable=False)
    status = Column(String(16), nullable=False, default="ACTIVE")
    properties = Column(JSONB, nullable=False, default=dict)
    activated_at = Column(DateTime(timezone=True), nullable=True)
    last_seen_at = Column(DateTime(timezone=True), nullable=True)
    api_key_hash = Column(String(64), nullable=True)
    api_key_version = Column(Integer, nullable=False, default=0)
    key_rotated_at = Column(DateTime(timezone=True), nullable=True)
    key_revoked_at = Column(DateTime(timezone=True), nullable=True)
    firmware_version = Column(String(64), nullable=True)
    heartbeat_count = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc),
                         onupdate=lambda: datetime.now(timezone.utc))


class PlatformInvoice(PlatformBase):
    __tablename__ = "platform_invoices"
    __table_args__ = (
        UniqueConstraint("subscription_id", "period_start", "period_end", name="uq_platform_invoice_period"),
        CheckConstraint("total_amount > 0 AND amount_paid >= 0 AND amount_paid <= total_amount", name="ck_platform_invoices_amounts"),
        Index("ix_platform_invoices_tenant_status", "tenant_id", "status"),
    )
    id = Column(String(36), primary_key=True)
    tenant_id = Column(String(36), ForeignKey("platform_tenants.id", ondelete="RESTRICT"), nullable=False)
    subscription_id = Column(String(36), ForeignKey("platform_subscriptions.id", ondelete="RESTRICT"), nullable=False)
    period_start = Column(__import__("sqlalchemy").Date, nullable=False)
    period_end = Column(__import__("sqlalchemy").Date, nullable=False)
    due_date = Column(__import__("sqlalchemy").Date, nullable=False)
    description = Column(String(240), nullable=False)
    total_amount = Column(__import__("sqlalchemy").Numeric(12, 2), nullable=False)
    amount_paid = Column(__import__("sqlalchemy").Numeric(12, 2), nullable=False, default=0)
    status = Column(String(16), nullable=False, default="OPEN")
    paid_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))

    @property
    def amount_due(self):
        from decimal import Decimal
        return (self.total_amount or Decimal("0.00")) - (self.amount_paid or Decimal("0.00"))


class PlatformPayment(PlatformBase):
    __tablename__ = "platform_payments"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_platform_payments_idempotency"),
        CheckConstraint("amount > 0", name="ck_platform_payments_amount_positive"),
        Index("ix_platform_payments_invoice", "invoice_id", "status"),
    )
    id = Column(String(32), primary_key=True)
    invoice_id = Column(String(36), ForeignKey("platform_invoices.id", ondelete="RESTRICT"), nullable=False)
    tenant_id = Column(String(36), ForeignKey("platform_tenants.id", ondelete="RESTRICT"), nullable=False)
    amount = Column(__import__("sqlalchemy").Numeric(12, 2), nullable=False)
    method = Column(String(32), nullable=False)
    reference = Column(String(160), nullable=True)
    idempotency_key = Column(String(128), nullable=False)
    status = Column(String(16), nullable=False, default="PENDING")
    created_by = Column(String(36), nullable=False)
    reviewed_by = Column(String(36), nullable=True)
    review_reason = Column(String(500), nullable=True)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class PlatformAuditLog(PlatformBase):
    __tablename__ = "platform_audit_logs"
    __table_args__ = (Index("ix_platform_audit_tenant_created", "tenant_id", "created_at"),)
    id = Column(String(32), primary_key=True)
    actor_user_id = Column(String(36), nullable=False)
    tenant_id = Column(String(36), nullable=True)
    action = Column(String(64), nullable=False)
    entity_type = Column(String(32), nullable=False)
    entity_id = Column(String(36), nullable=False)
    previous_state = Column(String(24), nullable=True)
    new_state = Column(String(24), nullable=True)
    details = Column(JSONB, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))



class PlatformMemberInvitation(PlatformBase):
    """Single-use invitation binding an existing platform identity to one tenant."""
    __tablename__ = "platform_member_invitations"
    __table_args__ = (
        CheckConstraint(
            "role IN ('PROPERTY_MANAGER', 'STAFF', 'VIEWER')",
            name="ck_platform_member_invitations_role",
        ),
        CheckConstraint(
            "status IN ('PENDING', 'ACCEPTED', 'REVOKED', 'EXPIRED')",
            name="ck_platform_member_invitations_status",
        ),
        Index(
            "uq_platform_member_invitation_pending_target",
            "tenant_id", "invited_username",
            unique=True,
            postgresql_where=__import__("sqlalchemy").text("status = 'PENDING'"),
        ),
        Index("ix_platform_member_invitations_tenant_status", "tenant_id", "status"),
        UniqueConstraint("token_hash", name="uq_platform_member_invitations_token_hash"),
    )
    id = Column(String(36), primary_key=True)
    tenant_id = Column(String(36), ForeignKey("platform_tenants.id", ondelete="CASCADE"), nullable=False)
    invited_username = Column(String(254), nullable=False)
    role = Column(String(32), nullable=False)
    token_hash = Column(String(64), nullable=False)
    status = Column(String(16), nullable=False, default="PENDING")
    expires_at = Column(DateTime(timezone=True), nullable=False)
    created_by_user_id = Column(String(36), ForeignKey("platform_users.id", ondelete="RESTRICT"), nullable=False)
    accepted_by_user_id = Column(String(36), ForeignKey("platform_users.id", ondelete="SET NULL"), nullable=True)
    accepted_at = Column(DateTime(timezone=True), nullable=True)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
