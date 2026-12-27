"""Tenant-scoped people directory with organization-level authorization."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app import models, schemas
from app.access_control import (
    ADMIN_ROLES,
    accessible_organization_ids,
    require_organization_access,
)
from app.tenancy import TenantContext, get_tenant_context, get_tenant_db as get_db

router = APIRouter(prefix="/persons", tags=["人员管理(租户/公司员工/宿舍人员)"])


def _require_admin_for_unassigned(context: TenantContext) -> None:
    if context.is_platform_super_admin or context.tenant_role in ADMIN_ROLES:
        return
    raise HTTPException(status_code=403, detail="未关联组织的人员仅允许租户管理员管理")


@router.post("", response_model=schemas.PersonOut)
def create_person(
    payload: schemas.PersonCreate,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(get_tenant_context),
):
    if payload.organization_id:
        require_organization_access(db, context, payload.organization_id, write=True)
        if not db.get(models.Organization, payload.organization_id):
            raise HTTPException(404, "组织不存在")
    else:
        _require_admin_for_unassigned(context)

    person = models.Person(**payload.model_dump())
    db.add(person)
    db.commit()
    db.refresh(person)
    return person


@router.get("", response_model=list[schemas.PersonOut])
def list_persons(
    organization_id: str | None = None,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(get_tenant_context),
):
    query = db.query(models.Person)
    if organization_id:
        require_organization_access(db, context, organization_id)
        query = query.filter(models.Person.organization_id == organization_id)
    else:
        allowed = accessible_organization_ids(db, context)
        if allowed is None:
            return query.all()
        query = query.filter(models.Person.organization_id.in_(allowed))
    return query.all()


@router.get("/{person_id}", response_model=schemas.PersonOut)
def get_person(
    person_id: str,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(get_tenant_context),
):
    person = db.get(models.Person, person_id)
    if not person:
        raise HTTPException(404, "人员不存在")
    if person.organization_id:
        require_organization_access(db, context, person.organization_id)
    else:
        _require_admin_for_unassigned(context)
    return person


@router.delete("/{person_id}")
def deactivate_person(
    person_id: str,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(get_tenant_context),
):
    """人员离职/退宿：置为非活跃，不再计入按人数收费。"""
    person = db.get(models.Person, person_id)
    if not person:
        raise HTTPException(404, "人员不存在")
    if person.organization_id:
        require_organization_access(db, context, person.organization_id, write=True)
    else:
        _require_admin_for_unassigned(context)
    if person.person_type == models.PersonType.EMPLOYEE:
        employee = db.query(models.EmployeeProfile).filter(
            models.EmployeeProfile.person_id == person.id
        ).one_or_none()
        if employee and employee.employment_status != "LEFT":
            raise HTTPException(
                status_code=409,
                detail="员工必须通过 /dormitory/employees/{employee_id}/offboard 办理离职，确保住宿和门禁权限同步撤销",
            )
        active_credentials = db.query(models.AccessCredential.id).filter(
            models.AccessCredential.person_id == person.id,
            models.AccessCredential.status == models.CredentialStatus.ACTIVE,
        ).first()
        if active_credentials:
            raise HTTPException(status_code=409, detail="员工仍有有效门禁凭证，必须先完成离职联动")
    person.is_active = False
    db.commit()
    return {"id": person_id, "is_active": False}
