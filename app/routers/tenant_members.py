"""Tenant member provisioning with subscription-plan user quota enforcement."""
import uuid
from fastapi import APIRouter, Depends, HTTPException
from passlib.context import CryptContext
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.platform_models import (
    PlatformAuditLog, PlatformMembership, PlatformSubscription, PlatformUser,
    SubscriptionPlan,
)
from app.tenancy import TenantContext, get_tenant_context, platform_session

router = APIRouter(prefix="/tenant/members", tags=["租户成员与用户配额"])
_passwords = CryptContext(schemes=["bcrypt"], deprecated="auto")
_ALLOWED_ROLES = {"PROPERTY_MANAGER", "STAFF", "VIEWER"}


class MemberCreate(BaseModel):
    username: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=12, max_length=72)
    role: str = Field(pattern="^(PROPERTY_MANAGER|STAFF|VIEWER)$")


def get_db():
    db = platform_session()
    try:
        yield db
    finally:
        db.close()


def require_member_admin(context: TenantContext):
    if context.is_platform_super_admin:
        return
    if context.tenant_role not in {"TENANT_OWNER", "TENANT_ADMIN"}:
        raise HTTPException(status_code=403, detail="仅租户所有者或管理员可以管理成员")


@router.get("")
def list_members(context: TenantContext = Depends(get_tenant_context),
                 db: Session = Depends(get_db)):
    require_member_admin(context)
    rows = db.query(PlatformMembership, PlatformUser).join(
        PlatformUser, PlatformUser.id == PlatformMembership.user_id
    ).filter(
        PlatformMembership.tenant_id == context.tenant_id,
        PlatformMembership.is_active.is_(True),
    ).order_by(PlatformUser.username).all()
    return [
        {"user_id": membership.user_id, "username": user.username,
         "role": membership.role, "is_active": membership.is_active,
         "created_at": membership.created_at}
        for membership, user in rows
    ]


@router.post("", status_code=201)
def create_member(payload: MemberCreate,
                  context: TenantContext = Depends(get_tenant_context),
                  db: Session = Depends(get_db)):
    require_member_admin(context)
    try:
        # Serialize all membership additions for this tenant on its subscription
        # row; count and insert occur in this same platform-DB transaction.
        subscription = db.execute(
            select(PlatformSubscription).where(
                PlatformSubscription.tenant_id == context.tenant_id,
                PlatformSubscription.status.in_(("TRIAL", "ACTIVE", "PAST_DUE", "GRACE_PERIOD")),
            ).with_for_update()
        ).scalar_one_or_none()
        if subscription is None:
            raise HTTPException(status_code=403, detail="当前租户没有有效订阅，无法增加成员")
        plan = db.get(SubscriptionPlan, subscription.plan_id)
        if plan is None:
            raise HTTPException(status_code=503, detail="订阅套餐配置缺失")

        active_count = db.query(func.count(PlatformMembership.id)).filter(
            PlatformMembership.tenant_id == context.tenant_id,
            PlatformMembership.is_active.is_(True),
        ).scalar() or 0
        if active_count >= plan.max_users:
            raise HTTPException(status_code=409, detail={
                "code": "PLAN_QUOTA_EXCEEDED", "resource": "users",
                "limit": plan.max_users, "current": active_count,
                "message": "已达到套餐的用户数量上限，请升级套餐",
            })

        user = db.query(PlatformUser).filter_by(username=payload.username).one_or_none()
        if user is None:
            user = PlatformUser(
                id=str(uuid.uuid4()), username=payload.username,
                password_hash=_passwords.hash(payload.password), is_active=True,
                is_platform_super_admin=False,
            )
            db.add(user)
            db.flush()
        elif not user.is_active:
            raise HTTPException(status_code=409, detail="该账号已停用，不能加入租户")
        existing = db.query(PlatformMembership).filter_by(
            user_id=user.id, tenant_id=context.tenant_id,
        ).one_or_none()
        if existing:
            if existing.is_active:
                raise HTTPException(status_code=409, detail="该用户已经是当前租户成员")
            existing.is_active = True
            existing.role = payload.role
            membership = existing
        else:
            membership = PlatformMembership(
                id=str(uuid.uuid4()), user_id=user.id,
                tenant_id=context.tenant_id, role=payload.role, is_active=True,
            )
            db.add(membership)

        db.add(PlatformAuditLog(
            id=uuid.uuid4().hex, actor_user_id=context.user_id,
            tenant_id=context.tenant_id, action="TENANT_MEMBER_CREATED",
            entity_type="membership", entity_id=membership.id,
            previous_state="INACTIVE" if existing else None,
            new_state=payload.role,
            details={"username": payload.username, "role": payload.role},
        ))
        db.commit()
        db.refresh(membership)
        return {"user_id": user.id, "username": user.username,
                "role": membership.role, "is_active": membership.is_active}
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="账号或租户成员记录发生并发冲突，请重试") from exc
