from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app import models, schemas
from app.tenancy import get_tenant_db as get_db

router = APIRouter(tags=["楼栋与房间"])


@router.post("/buildings", response_model=schemas.BuildingOut)
def create_building(payload: schemas.BuildingCreate, db: Session = Depends(get_db)):
    if not db.get(models.Organization, payload.organization_id):
        raise HTTPException(404, "组织不存在")
    b = models.Building(**payload.model_dump())
    db.add(b)
    db.commit()
    db.refresh(b)
    return b


@router.get("/buildings", response_model=list[schemas.BuildingOut])
def list_buildings(db: Session = Depends(get_db)):
    return db.query(models.Building).all()


@router.post("/rooms", response_model=schemas.RoomOut)
def create_room(payload: schemas.RoomCreate, db: Session = Depends(get_db)):
    if not db.get(models.Building, payload.building_id):
        raise HTTPException(404, "楼栋不存在")
    existing = db.query(models.Room).filter_by(
        building_id=payload.building_id, code=payload.code).first()
    if existing:
        raise HTTPException(400, "该楼栋下房号已存在")
    r = models.Room(**payload.model_dump())
    db.add(r)
    db.commit()
    db.refresh(r)
    return r


@router.get("/rooms", response_model=list[schemas.RoomOut])
def list_rooms(building_id: str | None = None, status: models.RoomStatus | None = None,
               db: Session = Depends(get_db)):
    q = db.query(models.Room)
    if building_id:
        q = q.filter(models.Room.building_id == building_id)
    if status:
        q = q.filter(models.Room.status == status)
    return q.all()


@router.get("/rooms/{room_id}", response_model=schemas.RoomOut)
def get_room(room_id: str, db: Session = Depends(get_db)):
    room = db.get(models.Room, room_id)
    if not room:
        raise HTTPException(404, "房间不存在")
    return room
