"""Tenant-scoped parking inventory, permits, entry/exit and fee invoices."""
import math
import uuid
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import models, schemas
from app.access_control import ADMIN_ROLES, accessible_organization_ids, require_organization_access
from app.resource_scope import require_person_access
from app.tenancy import TenantContext, get_tenant_context, get_tenant_db

router = APIRouter(prefix="/parking", tags=["停车管理"])
MANAGER_ROLES = ADMIN_ROLES | {"PROPERTY_MANAGER"}


def _require_manager(context: TenantContext):
    if not (context.is_platform_super_admin or context.tenant_role in MANAGER_ROLES):
        raise HTTPException(status_code=403, detail="仅租户管理员或物业经理可管理停车资源")


def _get_space(db: Session, space_id: str, *, lock: bool = False):
    query = db.query(models.ParkingSpace).filter(models.ParkingSpace.id == space_id)
    if lock:
        query = query.with_for_update()
    record = query.one_or_none()
    if record is None:
        raise HTTPException(status_code=404, detail="停车位不存在")
    return record


def _get_session(db: Session, session_id: str, *, lock: bool = False):
    query = db.query(models.ParkingSession).filter(models.ParkingSession.id == session_id)
    if lock:
        query = query.with_for_update()
    record = query.one_or_none()
    if record is None:
        raise HTTPException(status_code=404, detail="停车记录不存在")
    return record


def _add_event(db: Session, record: models.ParkingSession, context: TenantContext,
               event_type: str, note: str | None = None):
    db.add(models.ParkingSessionEvent(
        id=uuid.uuid4().hex, session_id=record.id,
        actor_user_id=context.user_id, event_type=event_type,
        note=note.strip() if note else None,
    ))


def _require_org_write(db: Session, context: TenantContext, organization_id: str):
    require_organization_access(db, context, organization_id, write=True)


@router.post("/spaces", response_model=schemas.ParkingSpaceOut, status_code=201)
def create_parking_space(
    payload: schemas.ParkingSpaceCreate,
    db: Session = Depends(get_tenant_db),
    context: TenantContext = Depends(get_tenant_context),
):
    _require_manager(context)
    _require_org_write(db, context, payload.organization_id)
    record = models.ParkingSpace(
        id=uuid.uuid4().hex, organization_id=payload.organization_id,
        space_code=payload.space_code.strip().upper(),
        location=payload.location.strip() if payload.location else None,
        hourly_rate_usd=Decimal(str(payload.hourly_rate_usd)),
        status="AVAILABLE",
    )
    if not record.space_code:
        raise HTTPException(status_code=422, detail="停车位编号不能为空")
    db.add(record)
    try:
        db.commit()
        db.refresh(record)
        return record
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="该组织的停车位编号已存在") from exc


@router.get("/spaces", response_model=list[schemas.ParkingSpaceOut])
def list_parking_spaces(
    organization_id: str | None = None,
    status: models.ParkingSpaceStatus | None = None,
    db: Session = Depends(get_tenant_db),
    context: TenantContext = Depends(get_tenant_context),
):
    query = db.query(models.ParkingSpace)
    allowed = accessible_organization_ids(db, context)
    if allowed is not None:
        query = query.filter(models.ParkingSpace.organization_id.in_(allowed))
    if organization_id:
        require_organization_access(db, context, organization_id)
        query = query.filter(models.ParkingSpace.organization_id == organization_id)
    if status:
        query = query.filter(models.ParkingSpace.status == status.value)
    return query.order_by(models.ParkingSpace.space_code.asc()).all()


@router.post("/spaces/{space_id}/status", response_model=schemas.ParkingSpaceOut)
def update_parking_space_status(
    space_id: str,
    payload: schemas.ParkingSpaceStatusUpdate,
    db: Session = Depends(get_tenant_db),
    context: TenantContext = Depends(get_tenant_context),
):
    _require_manager(context)
    space = _get_space(db, space_id, lock=True)
    _require_org_write(db, context, space.organization_id)
    if payload.status.value == "OCCUPIED" and space.status != "OCCUPIED":
        raise HTTPException(status_code=422, detail="停车位占用状态只能由车辆入场流程设置")
    if space.status == "OCCUPIED" and payload.status.value != "OCCUPIED":
        raise HTTPException(status_code=409, detail="停车位有车辆停放，不能修改状态")
    active_session = db.query(models.ParkingSession.id).filter(
        models.ParkingSession.space_id == space.id,
        models.ParkingSession.status == "IN_PARKING",
    ).first()
    if active_session and payload.status.value != "OCCUPIED":
        raise HTTPException(status_code=409, detail="停车位存在进行中的停车记录")
    space.status = payload.status.value
    db.commit()
    db.refresh(space)
    return space


@router.post("/vehicles", response_model=schemas.VehicleOut, status_code=201)
def create_vehicle(
    payload: schemas.VehicleCreate,
    db: Session = Depends(get_tenant_db),
    context: TenantContext = Depends(get_tenant_context),
):
    _require_manager(context)
    _require_org_write(db, context, payload.organization_id)
    if payload.person_id:
        person = require_person_access(db, context, payload.person_id, write=True)
        if person.organization_id != payload.organization_id:
            raise HTTPException(status_code=422, detail="车辆所有人不属于指定组织")
    plate = payload.plate_number.strip().upper()
    if not plate:
        raise HTTPException(status_code=422, detail="车牌号码不能为空")
    record = models.Vehicle(
        id=uuid.uuid4().hex, organization_id=payload.organization_id,
        person_id=payload.person_id, plate_number=plate,
        vehicle_type=payload.vehicle_type, make_model=payload.make_model,
        color=payload.color, is_active=True,
    )
    db.add(record)
    try:
        db.commit()
        db.refresh(record)
        return record
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="该组织已登记相同车牌") from exc


@router.get("/vehicles", response_model=list[schemas.VehicleOut])
def list_vehicles(
    organization_id: str | None = None,
    db: Session = Depends(get_tenant_db),
    context: TenantContext = Depends(get_tenant_context),
):
    query = db.query(models.Vehicle)
    allowed = accessible_organization_ids(db, context)
    if allowed is not None:
        query = query.filter(models.Vehicle.organization_id.in_(allowed))
    if organization_id:
        require_organization_access(db, context, organization_id)
        query = query.filter(models.Vehicle.organization_id == organization_id)
    return query.order_by(models.Vehicle.plate_number.asc()).all()


@router.post("/permits", response_model=schemas.ParkingPermitOut, status_code=201)
def create_parking_permit(
    payload: schemas.ParkingPermitCreate,
    db: Session = Depends(get_tenant_db),
    context: TenantContext = Depends(get_tenant_context),
):
    _require_manager(context)
    vehicle = db.query(models.Vehicle).filter(
        models.Vehicle.id == payload.vehicle_id
    ).with_for_update().one_or_none()
    if vehicle is None:
        raise HTTPException(status_code=404, detail="车辆不存在")
    _require_org_write(db, context, vehicle.organization_id)
    if not vehicle.is_active:
        raise HTTPException(status_code=409, detail="已停用车辆不能签发停车许可")
    if payload.valid_from.tzinfo is None or payload.valid_from.utcoffset() is None:
        raise HTTPException(status_code=422, detail="许可生效时间必须包含时区")
    if payload.valid_to and (payload.valid_to.tzinfo is None or payload.valid_to.utcoffset() is None):
        raise HTTPException(status_code=422, detail="许可失效时间必须包含时区")
    if payload.valid_to and payload.valid_to < payload.valid_from:
        raise HTTPException(status_code=422, detail="许可失效时间不能早于生效时间")
    if payload.space_id:
        space = _get_space(db, payload.space_id)
        if space.organization_id != vehicle.organization_id:
            raise HTTPException(status_code=422, detail="停车位与车辆不属于同一组织")
        if space.status in {"MAINTENANCE", "INACTIVE"}:
            raise HTTPException(status_code=409, detail="该停车位当前不可分配")
    record = models.ParkingPermit(
        id=uuid.uuid4().hex, organization_id=vehicle.organization_id,
        vehicle_id=vehicle.id, space_id=payload.space_id,
        valid_from=payload.valid_from, valid_to=payload.valid_to,
        status="ACTIVE", created_by=context.user_id,
    )
    db.add(record)
    try:
        db.commit()
        db.refresh(record)
        return record
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="该车辆已有有效停车许可") from exc


@router.get("/permits", response_model=list[schemas.ParkingPermitOut])
def list_parking_permits(
    organization_id: str | None = None,
    db: Session = Depends(get_tenant_db),
    context: TenantContext = Depends(get_tenant_context),
):
    query = db.query(models.ParkingPermit)
    allowed = accessible_organization_ids(db, context)
    if allowed is not None:
        query = query.filter(models.ParkingPermit.organization_id.in_(allowed))
    if organization_id:
        require_organization_access(db, context, organization_id)
        query = query.filter(models.ParkingPermit.organization_id == organization_id)
    return query.order_by(models.ParkingPermit.created_at.desc()).all()


@router.post("/permits/{permit_id}/revoke", response_model=schemas.ParkingPermitOut)
def revoke_parking_permit(
    permit_id: str,
    payload: schemas.ParkingAction,
    db: Session = Depends(get_tenant_db),
    context: TenantContext = Depends(get_tenant_context),
):
    _require_manager(context)
    permit = db.query(models.ParkingPermit).filter(
        models.ParkingPermit.id == permit_id
    ).with_for_update().one_or_none()
    if permit is None:
        raise HTTPException(status_code=404, detail="停车许可不存在")
    _require_org_write(db, context, permit.organization_id)
    if permit.status == "ACTIVE":
        active_session = db.query(models.ParkingSession.id).filter(
            models.ParkingSession.permit_id == permit.id,
            models.ParkingSession.status == "IN_PARKING",
        ).first()
        if active_session:
            raise HTTPException(status_code=409, detail="车辆仍在停车场内，不能撤销许可")
        permit.status = "REVOKED"
        permit.revoked_by = context.user_id
        permit.revoked_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(permit)
    return permit


@router.post("/entry", response_model=schemas.ParkingSessionOut, status_code=201)
def record_parking_entry(
    payload: schemas.ParkingEntryCreate,
    db: Session = Depends(get_tenant_db),
    context: TenantContext = Depends(get_tenant_context),
):
    vehicle = db.query(models.Vehicle).filter(
        models.Vehicle.id == payload.vehicle_id
    ).with_for_update().one_or_none()
    if vehicle is None:
        raise HTTPException(status_code=404, detail="车辆不存在")
    _require_org_write(db, context, vehicle.organization_id)
    if not vehicle.is_active:
        raise HTTPException(status_code=409, detail="车辆已停用")
    space = _get_space(db, payload.space_id, lock=True)
    if space.organization_id != vehicle.organization_id:
        raise HTTPException(status_code=422, detail="停车位与车辆不属于同一组织")
    if space.status != "AVAILABLE":
        raise HTTPException(status_code=409, detail="停车位当前不可用")
    now = datetime.now(timezone.utc)
    permit = db.query(models.ParkingPermit).filter(
        models.ParkingPermit.vehicle_id == vehicle.id,
        models.ParkingPermit.organization_id == vehicle.organization_id,
        models.ParkingPermit.status == "ACTIVE",
        models.ParkingPermit.valid_from <= now,
        (models.ParkingPermit.valid_to.is_(None) | (models.ParkingPermit.valid_to >= now)),
    ).with_for_update().one_or_none()
    if permit is None:
        raise HTTPException(status_code=409, detail="车辆没有当前有效的停车许可")
    if permit.space_id and permit.space_id != space.id:
        raise HTTPException(status_code=409, detail="车辆停车许可指定了其他停车位")
    active_session = db.query(models.ParkingSession.id).filter(
        models.ParkingSession.vehicle_id == vehicle.id,
        models.ParkingSession.status == "IN_PARKING",
    ).first()
    if active_session:
        raise HTTPException(status_code=409, detail="该车辆已有进行中的停车记录")
    record = models.ParkingSession(
        id=uuid.uuid4().hex, organization_id=vehicle.organization_id,
        vehicle_id=vehicle.id, space_id=space.id, permit_id=permit.id,
        entry_at=now, hourly_rate_snapshot_usd=Decimal(space.hourly_rate_usd),
        billable_hours=0, fee_amount_usd=Decimal("0.00"),
        status="IN_PARKING", checked_in_by=context.user_id,
    )
    db.add(record)
    space.status = "OCCUPIED"
    db.flush()
    _add_event(db, record, context, "ENTRY", "车辆已登记入场")
    try:
        db.commit()
        db.refresh(record)
        return record
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="车辆或停车位已有进行中的停车记录") from exc


@router.get("/sessions", response_model=schemas.ParkingSessionListOut)
def list_parking_sessions(
    organization_id: str | None = None,
    status: models.ParkingSessionStatus | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_tenant_db),
    context: TenantContext = Depends(get_tenant_context),
):
    query = db.query(models.ParkingSession)
    allowed = accessible_organization_ids(db, context)
    if allowed is not None:
        query = query.filter(models.ParkingSession.organization_id.in_(allowed))
    if organization_id:
        require_organization_access(db, context, organization_id)
        query = query.filter(models.ParkingSession.organization_id == organization_id)
    if status:
        query = query.filter(models.ParkingSession.status == status.value)
    total = query.count()
    items = query.order_by(models.ParkingSession.entry_at.desc()).offset(offset).limit(limit).all()
    return {"items": items, "total": total, "limit": limit, "offset": offset}


@router.post("/sessions/{session_id}/exit", response_model=schemas.ParkingSessionOut)
def record_parking_exit(
    session_id: str,
    payload: schemas.ParkingAction,
    db: Session = Depends(get_tenant_db),
    context: TenantContext = Depends(get_tenant_context),
):
    record = _get_session(db, session_id, lock=True)
    _require_org_write(db, context, record.organization_id)
    if record.status != "IN_PARKING":
        raise HTTPException(status_code=409, detail="该停车记录已完成离场")
    now = datetime.now(timezone.utc)
    elapsed_seconds = max(0, (now - record.entry_at).total_seconds())
    billable_hours = max(1, math.ceil(elapsed_seconds / 3600))
    hourly_rate = Decimal(record.hourly_rate_snapshot_usd)
    fee = (hourly_rate * Decimal(billable_hours)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    vehicle = db.get(models.Vehicle, record.vehicle_id)
    record.exit_at = now
    record.billable_hours = billable_hours
    record.fee_amount_usd = fee
    record.status = "COMPLETED"
    record.checked_out_by = context.user_id
    space = _get_space(db, record.space_id, lock=True)
    space.status = "AVAILABLE"
    if fee > 0:
        invoice = models.Invoice(
            id=uuid.uuid4().hex, invoice_type=models.InvoiceType.OTHER,
            organization_id=record.organization_id,
            person_id=vehicle.person_id if vehicle else None,
            description=f"停车费 {vehicle.plate_number if vehicle else record.vehicle_id} · {billable_hours} 小时",
            period=now.strftime("%Y-%m"), amount_usd=fee,
            paid_amount_usd=Decimal("0.00"), status=models.InvoiceStatus.UNPAID,
            due_date=now.date(),
        )
        db.add(invoice)
        db.flush()
        record.invoice_id = invoice.id
    _add_event(db, record, context, "EXIT",
               payload.note or f"车辆已离场；计费 {billable_hours} 小时，金额 USD {fee}")
    db.commit()
    db.refresh(record)
    return record


@router.get("/sessions/{session_id}/events", response_model=list[schemas.ParkingSessionEventOut])
def list_parking_session_events(
    session_id: str,
    db: Session = Depends(get_tenant_db),
    context: TenantContext = Depends(get_tenant_context),
):
    record = _get_session(db, session_id)
    require_organization_access(db, context, record.organization_id)
    return db.query(models.ParkingSessionEvent).filter(
        models.ParkingSessionEvent.session_id == record.id
    ).order_by(models.ParkingSessionEvent.created_at.asc(), models.ParkingSessionEvent.id.asc()).all()
