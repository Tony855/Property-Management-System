"""Tenant administrator endpoints for organization-scoped access grants."""
import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app import models
from app.access_control import ADMIN_ROLES, OrganizationAccessGrant, SecurityAuditEvent
from app.platform_models import PlatformMembership, PlatformUser
from app.tenancy import TenantContext, get_tenant_context, get_tenant_db, platform_session

router = APIRouter(prefix="/organizations", tags=["组织级访问控制"])


class GrantRequest(BaseModel):
    user_id: str = Field(min_length=1, max_length=36)
    can_read: bool = True
    can_write: bool = False


def _require_admin(context: TenantContext):
    if not context.is_platform_super_admin and context.tenant_role not in ADMIN_ROLES:
        raise HTTPException(status_code=403, detail="仅企业所有者或企业管理员可分配组织权限")


def _require_active_tenant_member(user_id: str, tenant_id: str):
    platform_db = platform_session()
    try:
        user = platform_db.get(PlatformUser, user_id)
        membership = platform_db.query(PlatformMembership).filter(
            PlatformMembership.user_id == user_id,
            PlatformMembership.tenant_id == tenant_id,
            PlatformMembership.is_active.is_(True),
        ).one_or_none()
        if not user or not user.is_active or not membership:
            raise HTTPException(status_code=404, detail="目标用户不存在或不是当前企业的有效成员")
    finally:
        platform_db.close()


@router.post("/{organization_id}/access-grants")
def upsert_access_grant(
    organization_id: str,
    payload: GrantRequest,
    db: Session = Depends(get_tenant_db),
    context: TenantContext = Depends(get_tenant_context),
):
    _require_admin(context)
    if not db.get(models.Organization, organization_id):
        raise HTTPException(status_code=404, detail="组织不存在")
    _require_active_tenant_member(payload.user_id, context.tenant_id)
    # Write permission necessarily includes read permission.
    can_read = payload.can_read or payload.can_write
    if not can_read:
        raise HTTPException(status_code=422, detail="至少需要授予读取或写入权限")
    grant = db.query(OrganizationAccessGrant).filter_by(
        user_id=payload.user_id, organization_id=organization_id
    ).one_or_none()
    action = "organization.access_grant.updated" if grant else "organization.access_grant.created"
    if grant is None:
        grant = OrganizationAccessGrant(
            id=uuid.uuid4().hex, user_id=payload.user_id, organization_id=organization_id,
            created_by=context.user_id,
        )
        db.add(grant)
    grant.can_read = can_read
    grant.can_write = payload.can_write
    db.add(SecurityAuditEvent(
        actor_user_id=context.user_id, action=action, resource_type="organization",
        resource_id=organization_id, details=f"target_user_id={payload.user_id};read={can_read};write={payload.can_write}",
    ))
    db.commit()
    db.refresh(grant)
    return {"id": grant.id, "user_id": grant.user_id, "organization_id": grant.organization_id,
            "can_read": grant.can_read, "can_write": grant.can_write}


@router.get("/{organization_id}/access-grants")
def list_access_grants(
    organization_id: str,
    db: Session = Depends(get_tenant_db),
    context: TenantContext = Depends(get_tenant_context),
):
    _require_admin(context)
    if not db.get(models.Organization, organization_id):
        raise HTTPException(status_code=404, detail="组织不存在")
    grants = db.query(OrganizationAccessGrant).filter_by(organization_id=organization_id).all()
    return [{"id": g.id, "user_id": g.user_id, "can_read": g.can_read, "can_write": g.can_write} for g in grants]


@router.delete("/{organization_id}/access-grants/{user_id}")
def revoke_access_grant(
    organization_id: str,
    user_id: str,
    db: Session = Depends(get_tenant_db),
    context: TenantContext = Depends(get_tenant_context),
):
    _require_admin(context)
    grant = db.query(OrganizationAccessGrant).filter_by(
        organization_id=organization_id, user_id=user_id
    ).one_or_none()
    if grant is None:
        raise HTTPException(status_code=404, detail="权限记录不存在")
    db.add(SecurityAuditEvent(
        actor_user_id=context.user_id, action="organization.access_grant.revoked",
        resource_type="organization", resource_id=organization_id,
        details=f"target_user_id={user_id}",
    ))
    db.delete(grant)
    db.commit()
    return {"organization_id": organization_id, "user_id": user_id, "revoked": True}
