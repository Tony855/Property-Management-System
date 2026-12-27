"""Tenant device registry and subscription quota enforcement."""
import hashlib
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.platform_models import (
    PlatformAuditLog, PlatformDevice, PlatformSubscription, SubscriptionPlan,
)
from app.tenancy import TenantContext, get_tenant_context, platform_session

router = APIRouter(prefix="/tenant/devices", tags=["租户设备与设备配额"])
_ALLOWED_SUBSCRIPTION_STATES = ("TRIAL", "ACTIVE", "PAST_DUE", "GRACE_PERIOD")
_DEVICE_UID = re.compile(r"^[A-Z0-9][A-Z0-9._:-]{2,127}$")


class DeviceCreate(BaseModel):
    device_uid: str = Field(min_length=3, max_length=128)
    device_type: str = Field(min_length=2, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=1, max_length=120)
    properties: dict[str, Any] = Field(default_factory=dict)


def get_db():
    db = platform_session()
    try:
        yield db
    finally:
        db.close()


def require_device_admin(context: TenantContext):
    if context.is_platform_super_admin:
        return
    if context.tenant_role not in {"TENANT_OWNER", "TENANT_ADMIN"}:
        raise HTTPException(status_code=403, detail="仅租户所有者或管理员可以管理设备")


def _device_payload(device: PlatformDevice):
    return {
        "id": device.id,
        "tenant_id": device.tenant_id,
        "device_uid": device.device_uid,
        "device_type": device.device_type,
        "name": device.name,
        "status": device.status,
        "properties": device.properties,
        "activated_at": device.activated_at,
        "last_seen_at": device.last_seen_at,
        "is_online": bool(
            device.status == "ACTIVE" and device.last_seen_at is not None
            and timedelta(0) <= (datetime.now(timezone.utc) - (
                device.last_seen_at.replace(tzinfo=timezone.utc)
                if device.last_seen_at.tzinfo is None else device.last_seen_at
            )) <= timedelta(minutes=5)
        ),
        "firmware_version": device.firmware_version,
        "heartbeat_count": device.heartbeat_count,
        "has_device_key": bool(device.api_key_hash),
        "api_key_version": device.api_key_version,
        "key_rotated_at": device.key_rotated_at,
        "key_revoked_at": device.key_revoked_at,
        "created_at": device.created_at,
        "updated_at": device.updated_at,
    }


def _locked_subscription_and_plan(db: Session, tenant_id: str):
    subscription = db.execute(
        select(PlatformSubscription).where(
            PlatformSubscription.tenant_id == tenant_id,
            PlatformSubscription.status.in_(_ALLOWED_SUBSCRIPTION_STATES),
        ).with_for_update()
    ).scalar_one_or_none()
    if subscription is None:
        raise HTTPException(status_code=403, detail="当前租户没有有效订阅，无法管理设备")
    plan = db.get(SubscriptionPlan, subscription.plan_id)
    if plan is None:
        raise HTTPException(status_code=503, detail="订阅套餐配置缺失")
    return subscription, plan


def _active_device_count(db: Session, tenant_id: str) -> int:
    return db.query(func.count(PlatformDevice.id)).filter(
        PlatformDevice.tenant_id == tenant_id,
        PlatformDevice.status == "ACTIVE",
    ).scalar() or 0


def _audit(db: Session, context: TenantContext, device: PlatformDevice,
           action: str, previous: str | None, new: str):
    db.add(PlatformAuditLog(
        id=uuid.uuid4().hex,
        actor_user_id=context.user_id,
        tenant_id=context.tenant_id,
        action=action,
        entity_type="device",
        entity_id=device.id,
        previous_state=previous,
        new_state=new,
        details={"device_uid": device.device_uid, "device_type": device.device_type},
    ))


@router.get("")
def list_devices(context: TenantContext = Depends(get_tenant_context),
                 db: Session = Depends(get_db)):
    require_device_admin(context)
    devices = db.query(PlatformDevice).filter(
        PlatformDevice.tenant_id == context.tenant_id
    ).order_by(PlatformDevice.created_at.desc()).all()
    return [_device_payload(device) for device in devices]


@router.post("", status_code=201)
def register_device(payload: DeviceCreate,
                    context: TenantContext = Depends(get_tenant_context),
                    db: Session = Depends(get_db)):
    require_device_admin(context)
    device_uid = payload.device_uid.strip().upper()
    if not _DEVICE_UID.fullmatch(device_uid):
        raise HTTPException(status_code=422, detail="设备唯一标识仅允许字母、数字、点、下划线、冒号和连字符")
    try:
        _, plan = _locked_subscription_and_plan(db, context.tenant_id)
        active_count = _active_device_count(db, context.tenant_id)
        if active_count >= plan.max_devices:
            raise HTTPException(status_code=409, detail={
                "code": "PLAN_QUOTA_EXCEEDED", "resource": "devices",
                "limit": plan.max_devices, "current": active_count,
                "message": "已达到套餐的设备数量上限，请升级套餐",
            })
        existing = db.query(PlatformDevice).filter_by(device_uid=device_uid).one_or_none()
        if existing is not None:
            # A device identity is globally unique. Never let a tenant claim an
            # identifier that has already been registered, even if unbound later.
            raise HTTPException(status_code=409, detail="设备标识已注册，不能通过重复登记转移设备归属")
        now = datetime.now(timezone.utc)
        device_api_key = secrets.token_urlsafe(32)
        device = PlatformDevice(
            id=uuid.uuid4().hex, tenant_id=context.tenant_id,
            device_uid=device_uid, device_type=payload.device_type,
            name=payload.name.strip(), status="ACTIVE",
            properties=payload.properties, activated_at=now,
            api_key_hash=hashlib.sha256(device_api_key.encode("utf-8")).hexdigest(),
            api_key_version=1, key_rotated_at=now, key_revoked_at=None, heartbeat_count=0,
        )
        db.add(device)
        db.flush()
        _audit(db, context, device, "DEVICE_REGISTERED", None, "ACTIVE")
        db.commit()
        db.refresh(device)
        return {**_device_payload(device), "device_api_key": device_api_key}
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="设备标识发生并发登记冲突") from exc


def _transition_device(device_id: str, target: str, action: str,
                       context: TenantContext, db: Session):
    require_device_admin(context)
    try:
        device = db.query(PlatformDevice).filter(
            PlatformDevice.id == device_id,
            PlatformDevice.tenant_id == context.tenant_id,
        ).with_for_update().one_or_none()
        if device is None:
            raise HTTPException(status_code=404, detail="设备不存在")
        previous = device.status
        if target == "ACTIVE":
            if previous != "INACTIVE":
                raise HTTPException(status_code=409, detail="只有已停用设备可以重新激活")
            _, plan = _locked_subscription_and_plan(db, context.tenant_id)
            active_count = _active_device_count(db, context.tenant_id)
            if active_count >= plan.max_devices:
                raise HTTPException(status_code=409, detail={
                    "code": "PLAN_QUOTA_EXCEEDED", "resource": "devices",
                    "limit": plan.max_devices, "current": active_count,
                    "message": "当前套餐设备配额已满，无法重新激活设备",
                })
            device.activated_at = datetime.now(timezone.utc)
        elif target == "INACTIVE":
            if previous != "ACTIVE":
                raise HTTPException(status_code=409, detail="只有运行中的设备可以停用")
        elif target == "UNBOUND":
            if previous == "UNBOUND":
                raise HTTPException(status_code=409, detail="设备已经解绑")
        device.status = target
        if target == "UNBOUND":
            # Terminal unbind immediately revokes the device credential.
            device.api_key_hash = None
            device.key_revoked_at = datetime.now(timezone.utc)
        _audit(db, context, device, action, previous, target)
        db.commit()
        db.refresh(device)
        return _device_payload(device)
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="设备状态发生并发冲突，请重试") from exc


@router.post("/{device_id}/activate")
def activate_device(device_id: str, context: TenantContext = Depends(get_tenant_context),
                    db: Session = Depends(get_db)):
    return _transition_device(device_id, "ACTIVE", "DEVICE_ACTIVATED", context, db)


@router.post("/{device_id}/deactivate")
def deactivate_device(device_id: str, context: TenantContext = Depends(get_tenant_context),
                      db: Session = Depends(get_db)):
    return _transition_device(device_id, "INACTIVE", "DEVICE_DEACTIVATED", context, db)


@router.post("/{device_id}/unbind")
def unbind_device(device_id: str, context: TenantContext = Depends(get_tenant_context),
                  db: Session = Depends(get_db)):
    # Unbinding is terminal in this batch. The globally unique device identity
    # remains reserved to this tenant; verified transfer is a separate workflow.
    return _transition_device(device_id, "UNBOUND", "DEVICE_UNBOUND", context, db)


@router.post("/{device_id}/rotate-key")
def rotate_device_key(device_id: str,
                      context: TenantContext = Depends(get_tenant_context),
                      db: Session = Depends(get_db)):
    require_device_admin(context)
    try:
        device = db.query(PlatformDevice).filter(
            PlatformDevice.id == device_id,
            PlatformDevice.tenant_id == context.tenant_id,
        ).with_for_update().one_or_none()
        if device is None:
            raise HTTPException(status_code=404, detail="设备不存在")
        if device.status == "UNBOUND":
            raise HTTPException(status_code=409, detail="已解绑设备不能轮换密钥")
        device_api_key = secrets.token_urlsafe(32)
        previous_version = device.api_key_version or 0
        device.api_key_hash = hashlib.sha256(device_api_key.encode("utf-8")).hexdigest()
        device.api_key_version = previous_version + 1
        device.key_rotated_at = datetime.now(timezone.utc)
        device.key_revoked_at = None
        _audit(db, context, device, "DEVICE_KEY_ROTATED",
               f"v{previous_version}", f"v{device.api_key_version}")
        db.commit()
        db.refresh(device)
        return {**_device_payload(device), "device_api_key": device_api_key}
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="设备密钥轮换发生并发冲突") from exc


@router.post("/{device_id}/revoke-key")
def revoke_device_key(device_id: str,
                      context: TenantContext = Depends(get_tenant_context),
                      db: Session = Depends(get_db)):
    require_device_admin(context)
    try:
        device = db.query(PlatformDevice).filter(
            PlatformDevice.id == device_id,
            PlatformDevice.tenant_id == context.tenant_id,
        ).with_for_update().one_or_none()
        if device is None:
            raise HTTPException(status_code=404, detail="设备不存在")
        if device.status == "UNBOUND":
            raise HTTPException(status_code=409, detail="已解绑设备的密钥已经撤销")
        if not device.api_key_hash:
            raise HTTPException(status_code=409, detail="设备当前没有有效密钥")
        previous_version = device.api_key_version or 0
        device.api_key_hash = None
        device.key_revoked_at = datetime.now(timezone.utc)
        _audit(db, context, device, "DEVICE_KEY_REVOKED",
               f"v{previous_version}", "REVOKED")
        db.commit()
        db.refresh(device)
        return _device_payload(device)
    except HTTPException:
        db.rollback()
        raise
