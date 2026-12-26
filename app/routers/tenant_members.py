"""Tenant member provisioning with subscription-plan user quota enforcement."""
import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from hmac import compare_digest

from fastapi import APIRouter, Depends, HTTPException
from passlib.context import CryptContext
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.platform_models import (
    PlatformAuditLog, PlatformMemberInvitation, PlatformMembership,
    PlatformSubscription, PlatformTenant, PlatformUser, SubscriptionPlan,
)
from app.tenancy import (
    PlatformIdentity, TenantContext, get_platform_identity,
    get_tenant_context, platform_session,
)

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
        if user is not None:
            # Never attach an existing global identity based only on a caller-
            # supplied username. That would let a tenant admin seize another
            # person's account. A verified invitation flow is required instead.
            raise HTTPException(
                status_code=409,
                detail="该账号已存在，必须通过已验证的邀请流程加入当前租户",
            )
        user = PlatformUser(
            id=str(uuid.uuid4()), username=payload.username,
            password_hash=_passwords.hash(payload.password), is_active=True,
            is_platform_super_admin=False,
        )
        db.add(user)
        db.flush()
        membership = PlatformMembership(
            id=str(uuid.uuid4()), user_id=user.id,
            tenant_id=context.tenant_id, role=payload.role, is_active=True,
        )
        db.add(membership)

        db.add(PlatformAuditLog(
            id=uuid.uuid4().hex, actor_user_id=context.user_id,
            tenant_id=context.tenant_id, action="TENANT_MEMBER_CREATED",
            entity_type="membership", entity_id=membership.id,
            previous_state=None,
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



class InvitationCreate(BaseModel):
    username: str = Field(min_length=3, max_length=254)
    role: str = Field(pattern="^(PROPERTY_MANAGER|STAFF|VIEWER)$")
    expires_in_hours: int = Field(default=72, ge=1, le=168)


class InvitationAccept(BaseModel):
    token: str = Field(min_length=32, max_length=128)


def _invitation_payload(invitation: PlatformMemberInvitation, include_token=None):
    result = {
        "id": invitation.id,
        "username": invitation.invited_username,
        "role": invitation.role,
        "status": invitation.status,
        "expires_at": invitation.expires_at,
        "created_at": invitation.created_at,
        "accepted_at": invitation.accepted_at,
        "revoked_at": invitation.revoked_at,
    }
    if include_token is not None:
        result["invitation_token"] = include_token
    return result


@router.post("/invitations", status_code=201)
def create_invitation(
    payload: InvitationCreate,
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    require_member_admin(context)
    username = payload.username.strip()
    normalized_username = username.casefold()
    try:
        now = datetime.now(timezone.utc)
        # Mark expired invitations before checking the partial unique pending-target index.
        db.query(PlatformMemberInvitation).filter(
            PlatformMemberInvitation.tenant_id == context.tenant_id,
            PlatformMemberInvitation.status == "PENDING",
            PlatformMemberInvitation.expires_at <= now,
        ).update({"status": "EXPIRED"}, synchronize_session=False)

        user = db.query(PlatformUser).filter(
            __import__("sqlalchemy").func.lower(PlatformUser.username) == normalized_username
        ).one_or_none()
        if user is None or not user.is_active:
            raise HTTPException(status_code=404, detail="指定账号不存在或已停用，邀请仅支持已有平台账号")
        if user.is_platform_super_admin:
            raise HTTPException(status_code=409, detail="平台超级管理员不能通过租户邀请分配角色")
        membership = db.query(PlatformMembership).filter(
            PlatformMembership.tenant_id == context.tenant_id,
            PlatformMembership.user_id == user.id,
            PlatformMembership.is_active.is_(True),
        ).one_or_none()
        if membership:
            raise HTTPException(status_code=409, detail="该账号已经是当前租户成员")

        existing = db.query(PlatformMemberInvitation).filter(
            PlatformMemberInvitation.tenant_id == context.tenant_id,
            PlatformMemberInvitation.invited_username == normalized_username,
            PlatformMemberInvitation.status == "PENDING",
        ).one_or_none()
        if existing:
            raise HTTPException(status_code=409, detail="该账号已有待处理邀请")

        raw_token = secrets.token_urlsafe(48)
        invitation = PlatformMemberInvitation(
            id=str(uuid.uuid4()),
            tenant_id=context.tenant_id,
            invited_username=normalized_username,
            role=payload.role,
            token_hash=hashlib.sha256(raw_token.encode("utf-8")).hexdigest(),
            status="PENDING",
            expires_at=now + timedelta(hours=payload.expires_in_hours),
            created_by_user_id=context.user_id,
        )
        db.add(invitation)
        db.flush()
        db.add(PlatformAuditLog(
            id=uuid.uuid4().hex, actor_user_id=context.user_id,
            tenant_id=context.tenant_id, action="TENANT_INVITATION_CREATED",
            entity_type="member_invitation", entity_id=invitation.id,
            previous_state=None, new_state="PENDING",
            details={"username": normalized_username, "role": payload.role,
                     "expires_at": invitation.expires_at.isoformat()},
        ))
        db.commit()
        db.refresh(invitation)
        # The raw token is returned exactly once. Only its SHA-256 digest is persisted.
        return _invitation_payload(invitation, include_token=raw_token)
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="邀请已被并发创建，请刷新后重试") from exc


@router.get("/invitations")
def list_invitations(
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    require_member_admin(context)
    rows = db.query(PlatformMemberInvitation).filter(
        PlatformMemberInvitation.tenant_id == context.tenant_id
    ).order_by(PlatformMemberInvitation.created_at.desc()).limit(200).all()
    now = datetime.now(timezone.utc)
    result = []
    for invitation in rows:
        item = _invitation_payload(invitation)
        if invitation.status == "PENDING" and invitation.expires_at <= now:
            item["status"] = "EXPIRED"
        result.append(item)
    return result


@router.post("/invitations/{invitation_id}/revoke")
def revoke_invitation(
    invitation_id: str,
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    require_member_admin(context)
    try:
        invitation = db.query(PlatformMemberInvitation).filter(
            PlatformMemberInvitation.id == invitation_id,
            PlatformMemberInvitation.tenant_id == context.tenant_id,
        ).with_for_update().one_or_none()
        if invitation is None:
            raise HTTPException(status_code=404, detail="邀请不存在")
        if invitation.status != "PENDING":
            raise HTTPException(status_code=409, detail="只有待处理邀请可以撤销")
        previous = invitation.status
        invitation.status = "REVOKED"
        invitation.revoked_at = datetime.now(timezone.utc)
        db.add(PlatformAuditLog(
            id=uuid.uuid4().hex, actor_user_id=context.user_id,
            tenant_id=context.tenant_id, action="TENANT_INVITATION_REVOKED",
            entity_type="member_invitation", entity_id=invitation.id,
            previous_state=previous, new_state="REVOKED",
            details={"username": invitation.invited_username},
        ))
        db.commit()
        db.refresh(invitation)
        return _invitation_payload(invitation)
    except HTTPException:
        db.rollback()
        raise


@router.post("/invitations/{invitation_id}/accept")
def accept_invitation(
    invitation_id: str,
    payload: InvitationAccept,
    identity: PlatformIdentity = Depends(get_platform_identity),
    db: Session = Depends(get_db),
):
    """Accept only when the authenticated global account matches the invite target."""
    try:
        invitation = db.query(PlatformMemberInvitation).filter(
            PlatformMemberInvitation.id == invitation_id
        ).with_for_update().one_or_none()
        if invitation is None:
            raise HTTPException(status_code=404, detail="邀请不存在或令牌无效")
        supplied_hash = hashlib.sha256(payload.token.encode("utf-8")).hexdigest()
        if not compare_digest(invitation.token_hash, supplied_hash):
            raise HTTPException(status_code=404, detail="邀请不存在或令牌无效")
        if invitation.invited_username != identity.username.casefold():
            raise HTTPException(status_code=403, detail="当前登录账号与邀请目标不一致")
        if invitation.status != "PENDING":
            raise HTTPException(status_code=409, detail="邀请已使用、撤销或失效")
        now = datetime.now(timezone.utc)
        if invitation.expires_at <= now:
            invitation.status = "EXPIRED"
            db.commit()
            raise HTTPException(status_code=410, detail="邀请已过期")
        tenant = db.get(PlatformTenant, invitation.tenant_id)
        if tenant is None or tenant.status != "ACTIVE":
            raise HTTPException(status_code=403, detail="目标租户当前不可用")

        subscription = db.execute(
            select(PlatformSubscription).where(
                PlatformSubscription.tenant_id == invitation.tenant_id,
                PlatformSubscription.status.in_(("TRIAL", "ACTIVE", "PAST_DUE", "GRACE_PERIOD")),
            ).with_for_update()
        ).scalar_one_or_none()
        if subscription is None:
            raise HTTPException(status_code=403, detail="当前租户没有有效订阅，无法加入成员")
        plan = db.get(SubscriptionPlan, subscription.plan_id)
        if plan is None:
            raise HTTPException(status_code=503, detail="订阅套餐配置缺失")
        active_count = db.query(func.count(PlatformMembership.id)).filter(
            PlatformMembership.tenant_id == invitation.tenant_id,
            PlatformMembership.is_active.is_(True),
        ).scalar() or 0
        if active_count >= plan.max_users:
            raise HTTPException(status_code=409, detail={
                "code": "PLAN_QUOTA_EXCEEDED", "resource": "users",
                "limit": plan.max_users, "current": active_count,
                "message": "已达到套餐的用户数量上限，请升级套餐",
            })

        membership = db.query(PlatformMembership).filter(
            PlatformMembership.tenant_id == invitation.tenant_id,
            PlatformMembership.user_id == identity.user_id,
        ).with_for_update().one_or_none()
        previous_role = membership.role if membership else None
        if membership and membership.is_active:
            raise HTTPException(status_code=409, detail="当前账号已经加入该租户")
        if membership:
            membership.role = invitation.role
            membership.is_active = True
        else:
            membership = PlatformMembership(
                id=str(uuid.uuid4()), user_id=identity.user_id,
                tenant_id=invitation.tenant_id, role=invitation.role, is_active=True,
            )
            db.add(membership)

        invitation.status = "ACCEPTED"
        invitation.accepted_by_user_id = identity.user_id
        invitation.accepted_at = now
        db.add(PlatformAuditLog(
            id=uuid.uuid4().hex, actor_user_id=identity.user_id,
            tenant_id=invitation.tenant_id, action="TENANT_INVITATION_ACCEPTED",
            entity_type="member_invitation", entity_id=invitation.id,
            previous_state="PENDING", new_state="ACCEPTED",
            details={"username": identity.username, "role": invitation.role,
                     "previous_membership_role": previous_role},
        ))
        db.commit()
        db.refresh(membership)
        return {"user_id": identity.user_id, "username": identity.username,
                "tenant_id": invitation.tenant_id, "role": membership.role,
                "is_active": membership.is_active, "invitation_status": invitation.status}
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="邀请接受发生并发冲突，请刷新后重试") from exc
