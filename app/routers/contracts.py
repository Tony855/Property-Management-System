from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app import models, schemas, billing
from app.tenancy import get_tenant_db as get_db

router = APIRouter(tags=["合同与租金"])


@router.post("/contracts", response_model=schemas.ContractOut)
def create_contract(payload: schemas.ContractCreate, db: Session = Depends(get_db)):
    room = db.get(models.Room, payload.room_id)
    person = db.get(models.Person, payload.person_id)
    if not room:
        raise HTTPException(404, "房间不存在")
    if not person:
        raise HTTPException(404, "人员不存在")
    c = models.Contract(**payload.model_dump())
    db.add(c)
    room.status = models.RoomStatus.OCCUPIED
    db.commit()
    db.refresh(c)
    return c


@router.get("/contracts", response_model=list[schemas.ContractOut])
def list_contracts(room_id: str | None = None, person_id: str | None = None,
                    db: Session = Depends(get_db)):
    q = db.query(models.Contract)
    if room_id:
        q = q.filter(models.Contract.room_id == room_id)
    if person_id:
        q = q.filter(models.Contract.person_id == person_id)
    return q.all()


@router.post("/contracts/{contract_id}/terminate")
def terminate_contract(contract_id: str, db: Session = Depends(get_db)):
    c = db.get(models.Contract, contract_id)
    if not c:
        raise HTTPException(404, "合同不存在")
    c.status = models.ContractStatus.TERMINATED
    room = db.get(models.Room, c.room_id)
    if room:
        room.status = models.RoomStatus.VACANT
    db.commit()
    return {"id": contract_id, "status": "terminated"}


@router.post("/invoices/rent", response_model=schemas.InvoiceOut)
def generate_rent_invoice(payload: schemas.RentInvoiceRequest, db: Session = Depends(get_db)):
    c = db.get(models.Contract, payload.contract_id)
    if not c:
        raise HTTPException(404, "合同不存在")
    if c.status != models.ContractStatus.ACTIVE:
        raise HTTPException(400, "合同不是有效状态,无法生成账单")
    return billing.create_rent_invoice(db, c, payload.period, payload.due_date)
