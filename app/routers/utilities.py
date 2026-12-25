from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app import models, schemas, billing
from app.resource_scope import require_room_access
from app.access_control import accessible_organization_ids
from app.tenancy import TenantContext, get_tenant_context, get_tenant_db as get_db

router = APIRouter(prefix="/utilities", tags=["水电管理与计费"])


@router.post("/meters", response_model=schemas.UtilityMeterOut)
def create_meter(payload: schemas.UtilityMeterCreate, db: Session = Depends(get_db),
                 context: TenantContext = Depends(get_tenant_context)):
    require_room_access(db, context, payload.room_id, write=True)
    meter = models.UtilityMeter(**payload.model_dump())
    db.add(meter)
    db.commit()
    db.refresh(meter)
    return meter


@router.get("/meters", response_model=list[schemas.UtilityMeterOut])
def list_meters(room_id: str | None = None, db: Session = Depends(get_db),
                context: TenantContext = Depends(get_tenant_context)):
    query = db.query(models.UtilityMeter).join(
        models.Room, models.UtilityMeter.room_id == models.Room.id
    ).join(models.Building, models.Room.building_id == models.Building.id)
    allowed = accessible_organization_ids(db, context)
    if allowed is not None:
        query = query.filter(models.Building.organization_id.in_(allowed))
    if room_id:
        require_room_access(db, context, room_id)
        query = query.filter(models.UtilityMeter.room_id == room_id)
    return query.all()


@router.post("/readings", response_model=schemas.UtilityReadingOut)
def submit_reading(payload: schemas.UtilityReadingCreate, db: Session = Depends(get_db),
                   context: TenantContext = Depends(get_tenant_context)):
    meter = db.get(models.UtilityMeter, payload.meter_id)
    if not meter:
        raise HTTPException(404, "水电表不存在")
    require_room_access(db, context, meter.room_id, write=True)
    try:
        return billing.create_utility_reading(
            db, meter, payload.reading_date, payload.reading_value)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/readings", response_model=list[schemas.UtilityReadingOut])
def list_readings(meter_id: str | None = None, db: Session = Depends(get_db),
                  context: TenantContext = Depends(get_tenant_context)):
    query = db.query(models.UtilityReading).join(
        models.UtilityMeter, models.UtilityReading.meter_id == models.UtilityMeter.id
    ).join(models.Room, models.UtilityMeter.room_id == models.Room.id).join(
        models.Building, models.Room.building_id == models.Building.id
    )
    allowed = accessible_organization_ids(db, context)
    if allowed is not None:
        query = query.filter(models.Building.organization_id.in_(allowed))
    if meter_id:
        meter = db.get(models.UtilityMeter, meter_id)
        if not meter:
            raise HTTPException(404, "水电表不存在")
        require_room_access(db, context, meter.room_id)
        query = query.filter(models.UtilityReading.meter_id == meter_id)
    return query.order_by(models.UtilityReading.reading_date.desc()).all()
