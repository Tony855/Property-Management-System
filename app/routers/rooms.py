from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app import models, schemas
from app.access_control import accessible_organization_ids, require_organization_access
from app.quotas import acquire_tenant_quota, ensure_quota_available
from app.tenancy import TenantContext, get_tenant_context, get_tenant_db as get_db

router = APIRouter(tags=["楼栋与房间"])


@router.post("/buildings", response_model=schemas.BuildingOut)
def create_building(payload: schemas.BuildingCreate, db: Session = Depends(get_db),
                    context: TenantContext = Depends(get_tenant_context)):
    require_organization_access(db, context, payload.organization_id, write=True)
    if not db.get(models.Organization, payload.organization_id):
        raise HTTPException(404, "组织不存在")
    quota = acquire_tenant_quota(context, "buildings")
    try:
        ensure_quota_available(quota, db.query(models.Building).count())
        building = models.Building(**payload.model_dump())
        db.add(building)
        db.commit()
        db.refresh(building)
        quota.close(commit=True)
        return building
    except Exception:
        db.rollback()
        quota.close(commit=False)
        raise


@router.get("/buildings", response_model=list[schemas.BuildingOut])
def list_buildings(db: Session = Depends(get_db), context: TenantContext = Depends(get_tenant_context)):
    query = db.query(models.Building)
    allowed = accessible_organization_ids(db, context)
    if allowed is not None:
        query = query.filter(models.Building.organization_id.in_(allowed))
    return query.all()


@router.post("/rooms", response_model=schemas.RoomOut)
def create_room(payload: schemas.RoomCreate, db: Session = Depends(get_db),
                context: TenantContext = Depends(get_tenant_context)):
    building = db.get(models.Building, payload.building_id)
    if not building:
        raise HTTPException(404, "楼栋不存在")
    require_organization_access(db, context, building.organization_id, write=True)
    existing = db.query(models.Room).filter_by(
        building_id=payload.building_id, code=payload.code).first()
    if existing:
        raise HTTPException(400, "该楼栋下房号已存在")

    quota = acquire_tenant_quota(context, "units")
    try:
        ensure_quota_available(quota, db.query(models.Room).count())
        room = models.Room(**payload.model_dump())
        db.add(room)
        db.commit()
        db.refresh(room)
        quota.close(commit=True)
        return room
    except Exception:
        db.rollback()
        quota.close(commit=False)
        raise


@router.get("/rooms", response_model=list[schemas.RoomOut])
def list_rooms(building_id: str | None = None, status: models.RoomStatus | None = None,
               db: Session = Depends(get_db), context: TenantContext = Depends(get_tenant_context)):
    query = db.query(models.Room).join(models.Building, models.Room.building_id == models.Building.id)
    allowed = accessible_organization_ids(db, context)
    if allowed is not None:
        query = query.filter(models.Building.organization_id.in_(allowed))
    if building_id:
        building = db.get(models.Building, building_id)
        if not building:
            raise HTTPException(404, "楼栋不存在")
        require_organization_access(db, context, building.organization_id)
        query = query.filter(models.Room.building_id == building_id)
    if status:
        query = query.filter(models.Room.status == status)
    return query.all()


@router.get("/rooms/{room_id}", response_model=schemas.RoomOut)
def get_room(room_id: str, db: Session = Depends(get_db),
             context: TenantContext = Depends(get_tenant_context)):
    room = db.get(models.Room, room_id)
    if not room:
        raise HTTPException(404, "房间不存在")
    building = db.get(models.Building, room.building_id)
    if not building:
        raise HTTPException(404, "房间不存在")
    require_organization_access(db, context, building.organization_id)
    return room
