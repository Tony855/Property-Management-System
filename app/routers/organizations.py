from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app import models, schemas
from app.access_control import accessible_organization_ids, require_organization_access
from app.tenancy import TenantContext, get_tenant_context, get_tenant_db as get_db

router = APIRouter(prefix="/organizations", tags=["组织管理(物业/公司/宿舍/出租房)"])


@router.post("", response_model=schemas.OrganizationOut)
def create_organization(payload: schemas.OrganizationCreate, db: Session = Depends(get_db)):
    org = models.Organization(**payload.model_dump())
    db.add(org)
    db.commit()
    db.refresh(org)
    return org


@router.get("", response_model=list[schemas.OrganizationOut])
def list_organizations(db: Session = Depends(get_db), context: TenantContext = Depends(get_tenant_context)):
    q = db.query(models.Organization)
    allowed = accessible_organization_ids(db, context)
    if allowed is not None:
        q = q.filter(models.Organization.id.in_(allowed))
    return q.all()


@router.get("/{org_id}", response_model=schemas.OrganizationOut)
def get_organization(org_id: str, db: Session = Depends(get_db), context: TenantContext = Depends(get_tenant_context)):
    require_organization_access(db, context, org_id)
    org = db.get(models.Organization, org_id)
    if not org:
        raise HTTPException(404, "组织不存在")
    return org


@router.get("/{org_id}/headcount")
def get_headcount(org_id: str, db: Session = Depends(get_db), context: TenantContext = Depends(get_tenant_context)):
    require_organization_access(db, context, org_id)
    org = db.get(models.Organization, org_id)
    if not org:
        raise HTTPException(404, "组织不存在")
    count = db.query(models.Person).filter(
        models.Person.organization_id == org_id,
        models.Person.is_active.is_(True),
    ).count()
    return {"organization_id": org_id, "headcount": count,
            "price_per_person": float(org.price_per_person),
            "estimated_monthly_usd": float(org.price_per_person) * count}
