"""Platform super-admin control-plane APIs, authenticated independently of tenant selection."""
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.platform_models import (
    PlatformAuditLog, PlatformDevice, PlatformInvoice, PlatformMembership,
    PlatformPayment, PlatformSubscription, PlatformTenant, PlatformUser,
)
from app.tenancy import PlatformIdentity, get_platform_identity, platform_session

router = APIRouter(prefix="/platform/admin", tags=["平台超级管理员"])


def get_platform_db():
    db = platform_session()
    try:
        yield db
    finally:
        db.close()


def require_platform_admin(
    identity: PlatformIdentity = Depends(get_platform_identity),
    db: Session = Depends(get_platform_db),
):
    user = db.get(PlatformUser, identity.user_id)
    if user is None or not user.is_active or not user.is_platform_super_admin:
        raise HTTPException(status_code=403, detail="仅平台超级管理员可以访问控制台")
    return user


class TenantStatusChange(BaseModel):
    status: str = Field(pattern="^(ACTIVE|SUSPENDED)$")
    reason: str = Field(min_length=3, max_length=500)


def _tenant_summary(db: Session, tenant: PlatformTenant):
    active_members = db.query(func.count(PlatformMembership.id)).filter(
        PlatformMembership.tenant_id == tenant.id,
        PlatformMembership.is_active.is_(True),
    ).scalar() or 0
    active_devices = db.query(func.count(PlatformDevice.id)).filter(
        PlatformDevice.tenant_id == tenant.id,
        PlatformDevice.status == "ACTIVE",
    ).scalar() or 0
    subscription = db.query(PlatformSubscription).filter(
        PlatformSubscription.tenant_id == tenant.id
    ).order_by(PlatformSubscription.created_at.desc()).first()
    return {
        "id": tenant.id,
        "slug": tenant.slug,
        "display_name": tenant.display_name,
        "status": tenant.status,
        "schema_revision": tenant.schema_revision,
        "last_error": tenant.last_error,
        "created_at": tenant.created_at,
        "updated_at": tenant.updated_at,
        "active_members": active_members,
        "active_devices": active_devices,
        "subscription": ({
            "id": subscription.id,
            "status": subscription.status,
            "billing_cycle": subscription.billing_cycle,
            "current_period_start": subscription.current_period_start,
            "current_period_end": subscription.current_period_end,
        } if subscription else None),
    }


@router.get("/overview")
def get_overview(
    _admin: PlatformUser = Depends(require_platform_admin),
    db: Session = Depends(get_platform_db),
):
    tenant_counts = dict(db.query(
        PlatformTenant.status, func.count(PlatformTenant.id)
    ).group_by(PlatformTenant.status).all())
    return {
        "tenants_total": sum(tenant_counts.values()),
        "tenants_by_status": tenant_counts,
        "users_total": db.query(func.count(PlatformUser.id)).scalar() or 0,
        "users_active": db.query(func.count(PlatformUser.id)).filter(
            PlatformUser.is_active.is_(True)
        ).scalar() or 0,
        "memberships_active": db.query(func.count(PlatformMembership.id)).filter(
            PlatformMembership.is_active.is_(True)
        ).scalar() or 0,
        "devices_active": db.query(func.count(PlatformDevice.id)).filter(
            PlatformDevice.status == "ACTIVE"
        ).scalar() or 0,
        "payments_pending": db.query(func.count(PlatformPayment.id)).filter(
            PlatformPayment.status == "PENDING"
        ).scalar() or 0,
        "invoices_open": db.query(func.count(PlatformInvoice.id)).filter(
            PlatformInvoice.status == "OPEN"
        ).scalar() or 0,
    }


@router.get("/tenants")
def list_tenants(
    q: str | None = Query(default=None, max_length=100),
    status: str | None = Query(default=None, pattern="^(PROVISIONING|PENDING_MIGRATION|ACTIVE|FAILED|SUSPENDED)$"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _admin: PlatformUser = Depends(require_platform_admin),
    db: Session = Depends(get_platform_db),
):
    query = db.query(PlatformTenant)
    if q:
        pattern = f"%{q.strip()}%"
        query = query.filter(
            PlatformTenant.slug.ilike(pattern)
            | PlatformTenant.display_name.ilike(pattern)
        )
    if status:
        query = query.filter(PlatformTenant.status == status)
    total = query.count()
    tenants = query.order_by(
        PlatformTenant.created_at.desc(), PlatformTenant.id
    ).offset(offset).limit(limit).all()
    return {
        "items": [_tenant_summary(db, tenant) for tenant in tenants],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.get("/tenants/{tenant_id}")
def get_tenant(
    tenant_id: str,
    _admin: PlatformUser = Depends(require_platform_admin),
    db: Session = Depends(get_platform_db),
):
    tenant = db.get(PlatformTenant, tenant_id)
    if tenant is None:
        raise HTTPException(status_code=404, detail="租户不存在")
    return _tenant_summary(db, tenant)


@router.patch("/tenants/{tenant_id}/status")
def change_tenant_status(
    tenant_id: str,
    payload: TenantStatusChange,
    admin: PlatformUser = Depends(require_platform_admin),
    db: Session = Depends(get_platform_db),
):
    if len(payload.reason.strip()) < 3:
        raise HTTPException(status_code=422, detail="操作原因不能为空且至少 3 个字符")
    try:
        tenant = db.query(PlatformTenant).filter(
            PlatformTenant.id == tenant_id
        ).with_for_update().one_or_none()
        if tenant is None:
            raise HTTPException(status_code=404, detail="租户不存在")
        if tenant.status not in {"ACTIVE", "SUSPENDED"}:
            raise HTTPException(
                status_code=409,
                detail="只有 ACTIVE 或 SUSPENDED 租户可以通过控制台切换状态",
            )
        previous = tenant.status
        if previous == payload.status:
            raise HTTPException(status_code=409, detail="租户已经处于目标状态")
        if payload.status == "ACTIVE":
            subscription = db.query(PlatformSubscription).filter(
                PlatformSubscription.tenant_id == tenant.id
            ).order_by(PlatformSubscription.created_at.desc()).with_for_update().first()
            if subscription is None or subscription.status not in {"TRIAL", "ACTIVE", "GRACE_PERIOD"}:
                raise HTTPException(
                    status_code=409,
                    detail="租户没有可恢复的有效订阅；请先处理订阅状态",
                )
        tenant.status = payload.status
        tenant.updated_at = datetime.now(timezone.utc)
        db.add(PlatformAuditLog(
            id=uuid.uuid4().hex,
            actor_user_id=admin.id,
            tenant_id=tenant.id,
            action="PLATFORM_TENANT_STATUS_CHANGED",
            entity_type="tenant",
            entity_id=tenant.id,
            previous_state=previous,
            new_state=payload.status,
            details={"reason": payload.reason.strip()},
        ))
        db.commit()
        db.refresh(tenant)
        return {
            "id": tenant.id,
            "slug": tenant.slug,
            "status": tenant.status,
            "updated_at": tenant.updated_at,
        }
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise


@router.get("/audit-logs")
def list_platform_audit_logs(
    tenant_id: str | None = Query(default=None, max_length=36),
    action: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _admin: PlatformUser = Depends(require_platform_admin),
    db: Session = Depends(get_platform_db),
):
    query = db.query(PlatformAuditLog)
    if tenant_id:
        query = query.filter(PlatformAuditLog.tenant_id == tenant_id)
    if action:
        query = query.filter(PlatformAuditLog.action == action)
    total = query.count()
    rows = query.order_by(
        PlatformAuditLog.created_at.desc(), PlatformAuditLog.id.desc()
    ).offset(offset).limit(limit).all()
    return {
        "items": [{
            "id": row.id,
            "actor_user_id": row.actor_user_id,
            "tenant_id": row.tenant_id,
            "action": row.action,
            "entity_type": row.entity_type,
            "entity_id": row.entity_id,
            "previous_state": row.previous_state,
            "new_state": row.new_state,
            "details": row.details,
            "created_at": row.created_at,
        } for row in rows],
        "total": total,
        "limit": limit,
        "offset": offset,
    }
