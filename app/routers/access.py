"""Organization-scoped access credential administration and device attempts."""
import hashlib
import hmac
import os
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import models, schemas
from app.access_control import SecurityAuditEvent, accessible_organization_ids
from app.resource_scope import require_person_access, require_room_access
from app.tenancy import TenantContext, get_tenant_context, get_tenant_db as get_db

router = APIRouter(prefix="/access", tags=["门禁管理(权限/开门记录)"])


def _credential_digest(code: str) -> str:
    return hashlib.sha256(code.encode("utf-8")).hexdigest()


def _audit(db: Session, context: TenantContext, action: str, credential_id: str, room_id: str):
    db.add(SecurityAuditEvent(
        actor_user_id=context.user_id, action=action,
        resource_type="access_credential", resource_id=credential_id,
        details=f"room_id={room_id}",
    ))


@router.post("/credentials", response_model=schemas.AccessCredentialIssuedOut, status_code=201)
def issue_credential(payload: schemas.AccessCredentialCreate, db: Session = Depends(get_db),
                     context: TenantContext = Depends(get_tenant_context)):
    room, building = require_room_access(db, context, payload.room_id, write=True)
    person = require_person_access(db, context, payload.person_id, write=True)
    if not person.is_active:
        raise HTTPException(status_code=409, detail="已停用人员不能签发门禁凭证")
    if person.organization_id and person.organization_id != building.organization_id:
        # Employees belong to their employer organization while their assigned
        # dormitory room belongs to a separate dormitory organization. Permit
        # this only for an active employee and an explicitly linked company/
        # dormitory pair; all other cross-organization credentials remain denied.
        employee = db.query(models.EmployeeProfile).filter(
            models.EmployeeProfile.person_id == person.id,
            models.EmployeeProfile.organization_id == person.organization_id,
            models.EmployeeProfile.employment_status == "ACTIVE",
        ).one_or_none()
        linked = db.query(models.DormitoryOrganizationLink.id).filter(
            models.DormitoryOrganizationLink.company_organization_id == person.organization_id,
            models.DormitoryOrganizationLink.dormitory_organization_id == building.organization_id,
            models.DormitoryOrganizationLink.is_active.is_(True),
        ).first()
        if employee is None or linked is None:
            raise HTTPException(status_code=422, detail="人员与房间组织不匹配，且未建立有效企业宿舍关系")
    if payload.valid_from and payload.valid_to and payload.valid_to < payload.valid_from:
        raise HTTPException(status_code=422, detail="凭证有效期结束日期不能早于开始日期")
    cred = models.AccessCredential(\n        person_id=payload.person_id, room_id=payload.room_id,\n        credential_hash=_credential_digest(payload.credential_code),\n        valid_from=payload.valid_from, valid_to=payload.valid_to,\n    )
    db.add(cred)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="凭证编码已存在") from exc
    _audit(db, context, "access.credential.issued", cred.id, room.id)
    db.commit()
    db.refresh(cred)
    result = schemas.AccessCredentialOut.model_validate(cred).model_dump()\n    result["credential_code"] = payload.credential_code\n    return result


@router.get("/credentials", response_model=list[schemas.AccessCredentialOut])
def list_credentials(person_id: str | None = None, room_id: str | None = None,
                     db: Session = Depends(get_db),
                     context: TenantContext = Depends(get_tenant_context)):
    query = db.query(models.AccessCredential).join(
        models.Room, models.AccessCredential.room_id == models.Room.id
    ).join(models.Building, models.Room.building_id == models.Building.id)
    allowed = accessible_organization_ids(db, context)
    if allowed is not None:
        query = query.filter(models.Building.organization_id.in_(allowed))
    if room_id:
        require_room_access(db, context, room_id)
        query = query.filter(models.AccessCredential.room_id == room_id)
    if person_id:
        require_person_access(db, context, person_id)
        query = query.filter(models.AccessCredential.person_id == person_id)
    return query.order_by(models.AccessCredential.created_at.desc()).all()


@router.post("/credentials/{credential_id}/revoke")
def revoke_credential(credential_id: str, db: Session = Depends(get_db),
                      context: TenantContext = Depends(get_tenant_context)):
    cred = db.get(models.AccessCredential, credential_id)
    if not cred:
        raise HTTPException(404, "权限不存在")
    require_room_access(db, context, cred.room_id, write=True)
    require_person_access(db, context, cred.person_id, write=True)
    if cred.status != models.CredentialStatus.REVOKED:
        cred.status = models.CredentialStatus.REVOKED
        _audit(db, context, "access.credential.revoked", cred.id, cred.room_id)
        db.commit()
    return {"id": credential_id, "status": "revoked"}


@router.post("/attempt", response_model=schemas.AccessLogOut)
def attempt_access(payload: schemas.AccessAttempt,
                   x_access_device_key: str | None = Header(default=None, alias="X-Access-Device-Key"),
                   db: Session = Depends(get_db)):
    expected = os.getenv("EPMS_ACCESS_DEVICE_API_KEY", "")
    if len(expected) < 32:
        raise HTTPException(status_code=503, detail="门禁设备接口尚未配置安全密钥")
    if not x_access_device_key or not hmac.compare_digest(x_access_device_key, expected):
        raise HTTPException(status_code=401, detail="门禁设备认证失败")
    if not db.get(models.Room, payload.room_id):
        raise HTTPException(status_code=404, detail="房间不存在")
    cred = db.query(models.AccessCredential).filter_by(
        credential_hash=_credential_digest(payload.credential_code), room_id=payload.room_id
    ).first()
    if not cred:
        log = models.AccessLog(credential_id=None, room_id=payload.room_id,
                               person_id=None, action=models.AccessAction.DENIED,
                               note="未知凭证")
    else:
        today = datetime.now(timezone.utc).date()
        valid = cred.status == models.CredentialStatus.ACTIVE
        if cred.valid_from and today < cred.valid_from:
            valid = False
        if cred.valid_to and today > cred.valid_to:
            valid = False
        log = models.AccessLog(
            credential_id=cred.id, room_id=cred.room_id, person_id=cred.person_id,
            action=models.AccessAction.GRANTED if valid else models.AccessAction.DENIED,
            note=None if valid else "凭证已失效/不在有效期内",
        )
    db.add(log)
    db.commit()
    db.refresh(log)
    return log


@router.get("/logs", response_model=list[schemas.AccessLogOut])
def list_logs(room_id: str | None = None, person_id: str | None = None,
              db: Session = Depends(get_db),
              context: TenantContext = Depends(get_tenant_context)):
    query = db.query(models.AccessLog).join(
        models.Room, models.AccessLog.room_id == models.Room.id
    ).join(models.Building, models.Room.building_id == models.Building.id).order_by(
        models.AccessLog.occurred_at.desc()
    )
    allowed = accessible_organization_ids(db, context)
    if allowed is not None:
        query = query.filter(models.Building.organization_id.in_(allowed))
    if room_id:
        require_room_access(db, context, room_id)
        query = query.filter(models.AccessLog.room_id == room_id)
    if person_id:
        require_person_access(db, context, person_id)
        query = query.filter(models.AccessLog.person_id == person_id)
    return query.limit(500).all()
