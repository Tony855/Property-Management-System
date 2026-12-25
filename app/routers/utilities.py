from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app import models, schemas, billing
from app.tenancy import get_tenant_db as get_db

router = APIRouter(prefix="/utilities", tags=["水电管理与计费"])


@router.post("/meters", response_model=schemas.UtilityMeterOut)
def create_meter(payload: schemas.UtilityMeterCreate, db: Session = Depends(get_db)):
    if not db.get(models.Room, payload.room_id):
        raise HTTPException(404, "房间不存在")
    m = models.UtilityMeter(**payload.model_dump())
    db.add(m)
    db.commit()
    db.refresh(m)
    return m


@router.get("/meters", response_model=list[schemas.UtilityMeterOut])
def list_meters(room_id: str | None = None, db: Session = Depends(get_db)):
    q = db.query(models.UtilityMeter)
    if room_id:
        q = q.filter(models.UtilityMeter.room_id == room_id)
    return q.all()


@router.post("/readings", response_model=schemas.UtilityReadingOut)
def submit_reading(payload: schemas.UtilityReadingCreate, db: Session = Depends(get_db)):
    meter = db.get(models.UtilityMeter, payload.meter_id)
    if not meter:
        raise HTTPException(404, "水电表不存在")
    try:
        return billing.create_utility_reading(
            db, meter, payload.reading_date, payload.reading_value)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("/readings", response_model=list[schemas.UtilityReadingOut])
def list_readings(meter_id: str | None = None, db: Session = Depends(get_db)):
    q = db.query(models.UtilityReading)
    if meter_id:
        q = q.filter(models.UtilityReading.meter_id == meter_id)
    return q.order_by(models.UtilityReading.reading_date.desc()).all()
