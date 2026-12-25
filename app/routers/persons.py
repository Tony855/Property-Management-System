from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app import models, schemas
from app.tenancy import get_tenant_db as get_db

router = APIRouter(prefix="/persons", tags=["人员管理(租户/公司员工/宿舍人员)"])


@router.post("", response_model=schemas.PersonOut)
def create_person(payload: schemas.PersonCreate, db: Session = Depends(get_db)):
    if payload.organization_id and not db.get(models.Organization, payload.organization_id):
        raise HTTPException(404, "组织不存在")
    p = models.Person(**payload.model_dump())
    db.add(p)
    db.commit()
    db.refresh(p)
    return p


@router.get("", response_model=list[schemas.PersonOut])
def list_persons(organization_id: str | None = None, db: Session = Depends(get_db)):
    q = db.query(models.Person)
    if organization_id:
        q = q.filter(models.Person.organization_id == organization_id)
    return q.all()


@router.get("/{person_id}", response_model=schemas.PersonOut)
def get_person(person_id: str, db: Session = Depends(get_db)):
    p = db.get(models.Person, person_id)
    if not p:
        raise HTTPException(404, "人员不存在")
    return p


@router.delete("/{person_id}")
def deactivate_person(person_id: str, db: Session = Depends(get_db)):
    """人员离职/退宿:置为非活跃,不再计入按人数收费"""
    p = db.get(models.Person, person_id)
    if not p:
        raise HTTPException(404, "人员不存在")
    p.is_active = False
    db.commit()
    return {"id": person_id, "is_active": False}
