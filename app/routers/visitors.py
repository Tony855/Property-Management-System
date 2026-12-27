"""Tenant-scoped visitor reservations, approval and entry/exit records."""
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app import models, schemas
from app.access_control import ADMIN_ROLES, accessible_organization_ids, require_organization_access
from app.resource_scope import require_person_access, require_room_access
from app.tenancy import TenantContext, get_tenant_context, get_tenant_db

router = APIRouter(prefix="/visitors", tags=["访客管理"])
MANAGER_ROLES = ADMIN_ROLES | {"PROPERTY_MANAGER"}


def _get_pass(db: Session, visitor_id: str, *, lock: bool = False):
    query = db.query(models.VisitorPass).filter(models.VisitorPass.id == visitor_id)
    if lock:
        query = query.with_for_update()
    record = query.one_or_none()
    if record is None:
        raise HTTPException(status_code=404, detail="访客预约不存在")
    return record


def _require_manager(context: TenantContext):
    if not (context.is_platform_super_admin or context.tenant_role in MANAGER_ROLES):
        raise HTTPException(status_code=403, detail="仅租户管理员或物业经理可审批访客")


def _add_event(db: Session, record: models.VisitorPass, context: TenantContext,
               event_type: str, note: str | None = None):
    db.add(models.VisitorPassEvent(
        id=uuid.uuid4().hex, visitor_pass_id=record.id,
        actor_user_id=context.user_id, event_type=event_type,
        note=note.strip() if note else None,
    ))


def _aware(value: datetime) -> bool:
    return value.tzinfo is not None and value.utcoffset() is not None


@router.post("", response_model=schemas.VisitorPassOut, status_code=201)
def create_visitor_pass(
    payload: schemas.VisitorPassCreate,
    db: Session = Depends(get_tenant_db),
    context: TenantContext = Depends(get_tenant_context),
):
    require_organization_access(db, context, payload.organization_id, write=True)
    if not _aware(payload.expected_start_at) or not _aware(payload.expected_end_at):
        raise HTTPException(status_code=422, detail="访客预约时间必须包含时区")
    if payload.expected_end_at <= payload.expected_start_at:
        raise HTTPException(status_code=422, detail="访客离开时间必须晚于到访时间")
    if len(payload.visitor_name.strip()) < 2 or len(payload.purpose.strip()) < 2:
        raise HTTPException(status_code=422, detail="访客姓名和来访事由不能为空")
    if payload.room_id:
        _, building = require_room_access(db, context, payload.room_id, write=True)
        if building.organization_id != payload.organization_id:
            raise HTTPException(status_code=422, detail="房间不属于指定组织")
    if payload.host_person_id:
        host = require_person_access(db, context, payload.host_person_id, write=True)
        if host.organization_id != payload.organization_id:
            raise HTTPException(status_code=422, detail="接待人不属于指定组织")
    now = datetime.now(timezone.utc)
    record = models.VisitorPass(
        id=uuid.uuid4().hex, organization_id=payload.organization_id,
        room_id=payload.room_id, host_person_id=payload.host_person_id,
        visitor_name=payload.visitor_name.strip(),
        visitor_phone=payload.visitor_phone.strip() if payload.visitor_phone else None,
        purpose=payload.purpose.strip(),
        expected_start_at=payload.expected_start_at,
        expected_end_at=payload.expected_end_at,
        status="PENDING", created_by=context.user_id,
        created_at=now, updated_at=now,
    )
    db.add(record)
    db.flush()
    _add_event(db, record, context, "CREATED", "访客预约已提交")
    db.commit()
    db.refresh(record)
    return record


@router.get("", response_model=schemas.VisitorPassListOut)
def list_visitor_passes(
    organization_id: str | None = None,
    status: models.VisitorStatus | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_tenant_db),
    context: TenantContext = Depends(get_tenant_context),
):
    query = db.query(models.VisitorPass)
    allowed = accessible_organization_ids(db, context)
    if allowed is not None:
        query = query.filter(models.VisitorPass.organization_id.in_(allowed))
    if organization_id:
        require_organization_access(db, context, organization_id)
        query = query.filter(models.VisitorPass.organization_id == organization_id)
    if status:
        query = query.filter(models.VisitorPass.status == status.value)
    total = query.count()
    items = query.order_by(
        models.VisitorPass.expected_start_at.desc(),
        models.VisitorPass.id.desc(),
    ).offset(offset).limit(limit).all()
    return {"items": items, "total": total, "limit": limit, "offset": offset}


@router.get("/{visitor_id}", response_model=schemas.VisitorPassOut)
def get_visitor_pass(
    visitor_id: str,
    db: Session = Depends(get_tenant_db),
    context: TenantContext = Depends(get_tenant_context),
):
    record = _get_pass(db, visitor_id)
    require_organization_access(db, context, record.organization_id)
    return record


@router.get("/{visitor_id}/events", response_model=list[schemas.VisitorPassEventOut])
def list_visitor_events(
    visitor_id: str,
    db: Session = Depends(get_tenant_db),
    context: TenantContext = Depends(get_tenant_context),
):
    record = _get_pass(db, visitor_id)
    require_organization_access(db, context, record.organization_id)
    return db.query(models.VisitorPassEvent).filter(
        models.VisitorPassEvent.visitor_pass_id == record.id
    ).order_by(models.VisitorPassEvent.created_at.asc(), models.VisitorPassEvent.id.asc()).all()


@router.post("/{visitor_id}/approve", response_model=schemas.VisitorPassOut)
def approve_visitor(
    visitor_id: str,
    payload: schemas.VisitorAction,
    db: Session = Depends(get_tenant_db),
    context: TenantContext = Depends(get_tenant_context),
):
    _require_manager(context)
    record = _get_pass(db, visitor_id, lock=True)
    require_organization_access(db, context, record.organization_id, write=True)
    if record.status != "PENDING":
        raise HTTPException(status_code=409, detail="只有待审批访客预约可以批准")
    record.status = "APPROVED"
    record.approved_by = context.user_id
    record.approved_at = datetime.now(timezone.utc)
    record.updated_at = record.approved_at
    _add_event(db, record, context, "APPROVED", payload.note or "访客预约已批准")
    db.commit()
    db.refresh(record)
    return record


@router.post("/{visitor_id}/reject", response_model=schemas.VisitorPassOut)
def reject_visitor(
    visitor_id: str,
    payload: schemas.VisitorAction,
    db: Session = Depends(get_tenant_db),
    context: TenantContext = Depends(get_tenant_context),
):
    _require_manager(context)
    record = _get_pass(db, visitor_id, lock=True)
    require_organization_access(db, context, record.organization_id, write=True)
    if record.status != "PENDING":
        raise HTTPException(status_code=409, detail="只有待审批访客预约可以拒绝")
    record.status = "REJECTED"
    record.updated_at = datetime.now(timezone.utc)
    _add_event(db, record, context, "REJECTED", payload.note or "访客预约已拒绝")
    db.commit()
    db.refresh(record)
    return record


@router.post("/{visitor_id}/cancel", response_model=schemas.VisitorPassOut)
def cancel_visitor(
    visitor_id: str,
    payload: schemas.VisitorAction,
    db: Session = Depends(get_tenant_db),
    context: TenantContext = Depends(get_tenant_context),
):
    _require_manager(context)
    record = _get_pass(db, visitor_id, lock=True)
    require_organization_access(db, context, record.organization_id, write=True)
    if record.status not in {"PENDING", "APPROVED"}:
        raise HTTPException(status_code=409, detail="当前状态的访客预约不能取消")
    record.status = "CANCELLED"
    record.updated_at = datetime.now(timezone.utc)
    _add_event(db, record, context, "CANCELLED", payload.note or "访客预约已取消")
    db.commit()
    db.refresh(record)
    return record


@router.post("/{visitor_id}/check-in", response_model=schemas.VisitorPassOut)
def check_in_visitor(
    visitor_id: str,
    payload: schemas.VisitorAction,
    db: Session = Depends(get_tenant_db),
    context: TenantContext = Depends(get_tenant_context),
):
    record = _get_pass(db, visitor_id, lock=True)
    require_organization_access(db, context, record.organization_id, write=True)
    if record.status != "APPROVED":
        raise HTTPException(status_code=409, detail="只有已批准的访客可以登记入场")
    now = datetime.now(timezone.utc)
    start = record.expected_start_at
    end = record.expected_end_at
    if start.tzinfo is None:
        start = start.replace(tzinfo=timezone.utc)
    if end.tzinfo is None:
        end = end.replace(tzinfo=timezone.utc)
    if now < start or now > end:
        raise HTTPException(status_code=409, detail="当前时间不在访客预约有效期内")
    record.status = "CHECKED_IN"
    record.checked_in_at = now
    record.updated_at = now
    _add_event(db, record, context, "CHECKED_IN", payload.note or "访客已登记入场")
    db.commit()
    db.refresh(record)
    return record


@router.post("/{visitor_id}/check-out", response_model=schemas.VisitorPassOut)
def check_out_visitor(
    visitor_id: str,
    payload: schemas.VisitorAction,
    db: Session = Depends(get_tenant_db),
    context: TenantContext = Depends(get_tenant_context),
):
    record = _get_pass(db, visitor_id, lock=True)
    require_organization_access(db, context, record.organization_id, write=True)
    if record.status != "CHECKED_IN":
        raise HTTPException(status_code=409, detail="只有已入场访客可以登记离场")
    now = datetime.now(timezone.utc)
    record.status = "CHECKED_OUT"
    record.checked_out_at = now
    record.updated_at = now
    _add_event(db, record, context, "CHECKED_OUT", payload.note or "访客已登记离场")
    db.commit()
    db.refresh(record)
    return record
