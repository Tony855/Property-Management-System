from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app import models, schemas, billing
from app.access_control import accessible_organization_ids
from app.resource_scope import require_person_access, require_room_access
from app.tenancy import TenantContext, get_tenant_context, get_tenant_db as get_db

router = APIRouter(tags=["合同与租金"])


@router.post("/contracts", response_model=schemas.ContractOut)
def create_contract(
    payload: schemas.ContractCreate,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(get_tenant_context),
):
    room, building = require_room_access(db, context, payload.room_id, write=True)
    person = require_person_access(db, context, payload.person_id, write=True)
    if person.organization_id and person.organization_id != building.organization_id:
        raise HTTPException(status_code=404, detail="人员不存在")
    contract = models.Contract(**payload.model_dump())
    db.add(contract)
    room.status = models.RoomStatus.OCCUPIED
    db.commit()
    db.refresh(contract)
    return contract


@router.get("/contracts", response_model=list[schemas.ContractOut])
def list_contracts(
    room_id: str | None = None,
    person_id: str | None = None,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(get_tenant_context),
):
    query = db.query(models.Contract).join(
        models.Room, models.Contract.room_id == models.Room.id
    ).join(models.Building, models.Room.building_id == models.Building.id)
    allowed = accessible_organization_ids(db, context)
    if allowed is not None:
        query = query.filter(models.Building.organization_id.in_(allowed))
    if room_id:
        require_room_access(db, context, room_id)
        query = query.filter(models.Contract.room_id == room_id)
    if person_id:
        require_person_access(db, context, person_id)
        query = query.filter(models.Contract.person_id == person_id)
    return query.all()


@router.post("/contracts/{contract_id}/terminate")
def terminate_contract(
    contract_id: str,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(get_tenant_context),
):
    contract = db.get(models.Contract, contract_id)
    if not contract:
        raise HTTPException(404, "合同不存在")
    room, _ = require_room_access(db, context, contract.room_id, write=True)
    contract.status = models.ContractStatus.TERMINATED
    room.status = models.RoomStatus.VACANT
    db.commit()
    return {"id": contract_id, "status": "terminated"}


@router.post("/invoices/rent", response_model=schemas.InvoiceOut)
def generate_rent_invoice(
    payload: schemas.RentInvoiceRequest,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(get_tenant_context),
):
    contract = db.get(models.Contract, payload.contract_id)
    if not contract:
        raise HTTPException(404, "合同不存在")
    require_room_access(db, context, contract.room_id, write=True)
    if contract.status != models.ContractStatus.ACTIVE:
        raise HTTPException(400, "合同不是有效状态,无法生成账单")
    return billing.create_rent_invoice(db, contract, payload.period, payload.due_date)
