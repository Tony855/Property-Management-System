"""Tenant-scoped maintenance work order lifecycle with immutable event history."""
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app import models, schemas
from app.access_control import ADMIN_ROLES, OrganizationAccessGrant, accessible_organization_ids, require_organization_access
from app.platform_models import PlatformMembership, PlatformUser
from app.resource_scope import require_person_access, require_room_access
from app.tenancy import TenantContext, get_tenant_context, get_tenant_db, platform_session

router = APIRouter(prefix="/maintenance/work-orders", tags=["维修工单"])

MANAGER_ROLES = ADMIN_ROLES | {"PROPERTY_MANAGER"}
ASSIGNED_WORKER_STATUSES = {"IN_PROGRESS", "WAITING_PARTS", "COMPLETED"}
ALLOWED_TRANSITIONS = {
    "SUBMITTED": {"ACCEPTED", "REJECTED", "CANCELLED"},
    "ACCEPTED": {"IN_PROGRESS", "CANCELLED"},
    "IN_PROGRESS": {"WAITING_PARTS", "COMPLETED", "CANCELLED"},
    "WAITING_PARTS": {"IN_PROGRESS", "CANCELLED"},
    "COMPLETED": set(),
    "REJECTED": set(),
    "CANCELLED": set(),
}
CATEGORIES = {"GENERAL", "PLUMBING", "ELECTRICAL", "HVAC", "ACCESS", "CLEANING", "OTHER"}


def _is_manager(context: TenantContext) -> bool:
    return context.is_platform_super_admin or context.tenant_role in MANAGER_ROLES


def _get_work_order(db: Session, work_order_id: str, *, lock: bool = False):
    query = db.query(models.MaintenanceWorkOrder).filter(
        models.MaintenanceWorkOrder.id == work_order_id
    )
    if lock:
        query = query.with_for_update()
    record = query.one_or_none()
    if record is None:
        raise HTTPException(status_code=404, detail="维修工单不存在")
    return record


def _add_event(db: Session, work_order: models.MaintenanceWorkOrder,
               context: TenantContext, event_type: str, note: str | None = None,
               previous_status: str | None = None, new_status: str | None = None):
    db.add(models.MaintenanceWorkOrderEvent(
        id=uuid.uuid4().hex, work_order_id=work_order.id,
        actor_user_id=context.user_id, event_type=event_type,
        previous_status=previous_status, new_status=new_status,
        note=note.strip() if note else None,
    ))



def _is_active_tenant_member(tenant_id: str, user_id: str) -> bool:
    platform_db = platform_session()
    try:
        membership = platform_db.query(PlatformMembership).join(
            PlatformUser, PlatformUser.id == PlatformMembership.user_id
        ).filter(
            PlatformMembership.tenant_id == tenant_id,
            PlatformMembership.user_id == user_id,
            PlatformMembership.is_active.is_(True),
            PlatformUser.is_active.is_(True),
            PlatformMembership.role != "VIEWER",
        ).one_or_none()
        return membership is not None
    finally:
        platform_db.close()


def _require_worker_or_manager(db: Session, context: TenantContext,
                               work_order: models.MaintenanceWorkOrder,
                               *, assigned_action: bool = False):
    require_organization_access(db, context, work_order.organization_id)
    if _is_manager(context):
        require_organization_access(db, context, work_order.organization_id, write=True)
        return
    if assigned_action and work_order.assigned_user_id == context.user_id and _is_active_tenant_member(context.tenant_id, context.user_id):
        return
    raise HTTPException(status_code=403, detail="当前账号无权操作该维修工单")


@router.post("", response_model=schemas.MaintenanceWorkOrderOut, status_code=201)
def create_work_order(
    payload: schemas.MaintenanceWorkOrderCreate,
    db: Session = Depends(get_tenant_db),
    context: TenantContext = Depends(get_tenant_context),
):
    require_organization_access(db, context, payload.organization_id, write=True)
    category = payload.category.strip().upper()
    if category not in CATEGORIES:
        raise HTTPException(status_code=422, detail="不支持的维修工单类别")
    if payload.room_id:
        _, building = require_room_access(db, context, payload.room_id, write=True)
        if building.organization_id != payload.organization_id:
            raise HTTPException(status_code=422, detail="房间不属于指定组织")
    if payload.reporter_person_id:
        person = require_person_access(db, context, payload.reporter_person_id, write=True)
        if person.organization_id != payload.organization_id:
            raise HTTPException(status_code=422, detail="报修人员不属于指定组织")
    now = datetime.now(timezone.utc)
    record = models.MaintenanceWorkOrder(
        id=uuid.uuid4().hex, organization_id=payload.organization_id,
        room_id=payload.room_id, reporter_person_id=payload.reporter_person_id,
        title=payload.title.strip(), description=payload.description.strip(),
        category=category, priority=payload.priority.value, status="SUBMITTED",
        created_by=context.user_id, created_at=now, updated_at=now,
    )
    try:
        db.add(record)
        db.flush()
        _add_event(db, record, context, "CREATED", "工单已提交", None, "SUBMITTED")
        db.commit()
        db.refresh(record)
        return record
    except Exception:
        db.rollback()
        raise


@router.get("")
def list_work_orders(
    status: models.WorkOrderStatus | None = None,
    priority: models.WorkOrderPriority | None = None,
    organization_id: str | None = None,
    assigned_to_me: bool = False,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_tenant_db),
    context: TenantContext = Depends(get_tenant_context),
):
    query = db.query(models.MaintenanceWorkOrder)
    allowed = accessible_organization_ids(db, context)
    if allowed is not None:
        query = query.filter(models.MaintenanceWorkOrder.organization_id.in_(allowed))
    if organization_id:
        require_organization_access(db, context, organization_id)
        query = query.filter(models.MaintenanceWorkOrder.organization_id == organization_id)
    if status:
        query = query.filter(models.MaintenanceWorkOrder.status == status.value)
    if priority:
        query = query.filter(models.MaintenanceWorkOrder.priority == priority.value)
    if assigned_to_me:
        query = query.filter(models.MaintenanceWorkOrder.assigned_user_id == context.user_id)
    total = query.count()
    items = query.order_by(
        models.MaintenanceWorkOrder.created_at.desc(),
        models.MaintenanceWorkOrder.id.desc(),
    ).offset(offset).limit(limit).all()
    return {"items": items, "total": total, "limit": limit, "offset": offset}


@router.get("/{work_order_id}", response_model=schemas.MaintenanceWorkOrderOut)
def get_work_order(
    work_order_id: str,
    db: Session = Depends(get_tenant_db),
    context: TenantContext = Depends(get_tenant_context),
):
    record = _get_work_order(db, work_order_id)
    require_organization_access(db, context, record.organization_id)
    return record


@router.post("/{work_order_id}/assign", response_model=schemas.MaintenanceWorkOrderOut)
def assign_work_order(
    work_order_id: str,
    payload: schemas.MaintenanceWorkOrderAssign,
    db: Session = Depends(get_tenant_db),
    context: TenantContext = Depends(get_tenant_context),
):
    if not _is_manager(context):
        raise HTTPException(status_code=403, detail="仅租户管理员或物业经理可分派工单")
    record = _get_work_order(db, work_order_id, lock=True)
    require_organization_access(db, context, record.organization_id, write=True)
    if record.status in {"COMPLETED", "REJECTED", "CANCELLED"}:
        raise HTTPException(status_code=409, detail="已关闭工单不能重新分派")
    target_id = payload.assigned_user_id
    if target_id:
        platform_db = platform_session()
        try:
            membership = platform_db.query(PlatformMembership).join(
                PlatformUser, PlatformUser.id == PlatformMembership.user_id
            ).filter(
                PlatformMembership.tenant_id == context.tenant_id,
                PlatformMembership.user_id == target_id,
                PlatformMembership.is_active.is_(True),
                PlatformUser.is_active.is_(True),
            ).one_or_none()
            if membership is None or membership.role == "VIEWER":
                raise HTTPException(status_code=422, detail="分派目标不是该租户的有效可执行成员")
            if membership.role not in ADMIN_ROLES:
                organization_grant = db.query(OrganizationAccessGrant).filter(
                    OrganizationAccessGrant.user_id == target_id,
                    OrganizationAccessGrant.organization_id == record.organization_id,
                    OrganizationAccessGrant.can_read.is_(True),
                ).one_or_none()
                if organization_grant is None:
                    raise HTTPException(status_code=422, detail="分派目标没有该组织的读取权限")
        finally:
            platform_db.close()
    previous = record.assigned_user_id
    record.assigned_user_id = target_id
    record.updated_at = datetime.now(timezone.utc)
    _add_event(db, record, context, "ASSIGNED", payload.note or "工单分派已更新",
               previous_status=record.status, new_status=record.status)
    try:
        db.commit()
        db.refresh(record)
        return record
    except Exception:
        db.rollback()
        raise


@router.post("/{work_order_id}/status", response_model=schemas.MaintenanceWorkOrderOut)
def update_work_order_status(
    work_order_id: str,
    payload: schemas.MaintenanceWorkOrderStatusUpdate,
    db: Session = Depends(get_tenant_db),
    context: TenantContext = Depends(get_tenant_context),
):
    record = _get_work_order(db, work_order_id, lock=True)
    target = payload.status.value
    current = record.status
    assigned_worker = record.assigned_user_id == context.user_id and _is_active_tenant_member(context.tenant_id, context.user_id)
    if target not in ALLOWED_TRANSITIONS.get(current, set()):
        raise HTTPException(status_code=409, detail=f"不允许从 {current} 转换到 {target}")
    if _is_manager(context):
        require_organization_access(db, context, record.organization_id, write=True)
    elif assigned_worker and target in ASSIGNED_WORKER_STATUSES:
        require_organization_access(db, context, record.organization_id)
    else:
        raise HTTPException(status_code=403, detail="当前账号无权更新该工单状态")
    now = datetime.now(timezone.utc)
    record.status = target
    record.updated_at = now
    if target == "ACCEPTED":
        record.accepted_at = now
    elif target == "IN_PROGRESS":
        record.started_at = record.started_at or now
    elif target == "COMPLETED":
        record.completed_at = now
        record.closed_at = now
    elif target in {"REJECTED", "CANCELLED"}:
        record.closed_at = now
    _add_event(db, record, context, "STATUS_CHANGED", payload.note, current, target)
    try:
        db.commit()
        db.refresh(record)
        return record
    except Exception:
        db.rollback()
        raise


@router.post("/{work_order_id}/comments", response_model=schemas.MaintenanceWorkOrderEventOut, status_code=201)
def add_work_order_comment(
    work_order_id: str,
    payload: schemas.MaintenanceWorkOrderComment,
    db: Session = Depends(get_tenant_db),
    context: TenantContext = Depends(get_tenant_context),
):
    record = _get_work_order(db, work_order_id, lock=True)
    _require_worker_or_manager(db, context, record, assigned_action=True)
    event = models.MaintenanceWorkOrderEvent(
        id=uuid.uuid4().hex, work_order_id=record.id,
        actor_user_id=context.user_id, event_type="COMMENT",
        previous_status=record.status, new_status=record.status,
        note=payload.note.strip(),
    )
    db.add(event)
    record.updated_at = datetime.now(timezone.utc)
    try:
        db.commit()
        db.refresh(event)
        return event
    except Exception:
        db.rollback()
        raise


@router.get("/{work_order_id}/events", response_model=list[schemas.MaintenanceWorkOrderEventOut])
def list_work_order_events(
    work_order_id: str,
    db: Session = Depends(get_tenant_db),
    context: TenantContext = Depends(get_tenant_context),
):
    record = _get_work_order(db, work_order_id)
    require_organization_access(db, context, record.organization_id)
    return db.query(models.MaintenanceWorkOrderEvent).filter(
        models.MaintenanceWorkOrderEvent.work_order_id == record.id
    ).order_by(models.MaintenanceWorkOrderEvent.created_at.asc()).all()
