"""Tenant-local organization grants and security audit events."""
import uuid
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import Boolean, CheckConstraint, Column, DateTime, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Session

from app.database import Base


class OrganizationAccessGrant(Base):
    __tablename__ = "organization_access_grants"
    __table_args__ = (
        UniqueConstraint("user_id", "organization_id", name="uq_org_access_user_org"),
        CheckConstraint("can_read = true OR can_write = true", name="ck_org_access_nonempty"),
        Index("ix_org_access_org", "organization_id"),
        Index("ix_org_access_user", "user_id"),
    )

    id = Column(String(32), primary_key=True, default=lambda: uuid.uuid4().hex)
    user_id = Column(String(36), nullable=False)
    organization_id = Column(String(32), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    can_read = Column(Boolean, nullable=False, default=True)
    can_write = Column(Boolean, nullable=False, default=False)
    created_by = Column(String(36), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class SecurityAuditEvent(Base):
    __tablename__ = "security_audit_events"
    __table_args__ = (
        Index("ix_security_audit_actor_time", "actor_user_id", "created_at"),
        Index("ix_security_audit_resource", "resource_type", "resource_id"),
    )

    id = Column(String(32), primary_key=True, default=lambda: uuid.uuid4().hex)
    actor_user_id = Column(String(36), nullable=False)
    action = Column(String(80), nullable=False)
    resource_type = Column(String(80), nullable=False)
    resource_id = Column(String(64), nullable=False)
    outcome = Column(String(24), nullable=False, default="SUCCESS")
    details = Column(String(500), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


ADMIN_ROLES = {"TENANT_OWNER", "TENANT_ADMIN"}


def can_access_organization(db: Session, context, organization_id: str, *, write: bool = False) -> bool:
    if context.is_platform_super_admin or context.tenant_role in ADMIN_ROLES:
        return True
    grant = db.query(OrganizationAccessGrant).filter(
        OrganizationAccessGrant.user_id == context.user_id,
        OrganizationAccessGrant.organization_id == organization_id,
    ).one_or_none()
    return bool(grant and (grant.can_write if write else grant.can_read))


def require_organization_access(db: Session, context, organization_id: str, *, write: bool = False) -> None:
    if not can_access_organization(db, context, organization_id, write=write):
        # Deliberately do not reveal whether an inaccessible organization exists.
        raise HTTPException(status_code=404, detail="组织不存在")


def accessible_organization_ids(db: Session, context, *, write: bool = False):
    if context.is_platform_super_admin or context.tenant_role in ADMIN_ROLES:
        return None
    query = db.query(OrganizationAccessGrant.organization_id).filter(
        OrganizationAccessGrant.user_id == context.user_id,
        OrganizationAccessGrant.can_write.is_(True) if write else OrganizationAccessGrant.can_read.is_(True),
    )
    return query
