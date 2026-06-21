from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app import models, schemas
from app.database import get_db

router = APIRouter(prefix="/access", tags=["门禁管理(权限/开门记录)"])


@router.post("/credentials", response_model=schemas.AccessCredentialOut)
def issue_credential(payload: schemas.AccessCredentialCreate, db: Session = Depends(get_db)):
    if not db.get(models.Person, payload.person_id):
        raise HTTPException(404, "人员不存在")
    if not db.get(models.Room, payload.room_id):
        raise HTTPException(404, "房间不存在")
    cred = models.AccessCredential(**payload.model_dump())
    db.add(cred)
    db.commit()
    db.refresh(cred)
    return cred


@router.get("/credentials", response_model=list[schemas.AccessCredentialOut])
def list_credentials(person_id: str | None = None, room_id: str | None = None,
                      db: Session = Depends(get_db)):
    q = db.query(models.AccessCredential)
    if person_id:
        q = q.filter(models.AccessCredential.person_id == person_id)
    if room_id:
        q = q.filter(models.AccessCredential.room_id == room_id)
    return q.all()


@router.post("/credentials/{credential_id}/revoke")
def revoke_credential(credential_id: str, db: Session = Depends(get_db)):
    cred = db.get(models.AccessCredential, credential_id)
    if not cred:
        raise HTTPException(404, "权限不存在")
    cred.status = models.CredentialStatus.REVOKED
    db.commit()
    return {"id": credential_id, "status": "revoked"}


@router.post("/attempt", response_model=schemas.AccessLogOut)
def attempt_access(payload: schemas.AccessAttempt, db: Session = Depends(get_db)):
    """模拟一次门禁刷卡/刷码尝试,记录开门成功或拒绝。"""
    cred = db.query(models.AccessCredential).filter_by(
        credential_code=payload.credential_code, room_id=payload.room_id).first()

    if not cred:
        log = models.AccessLog(
            credential_id="unknown", room_id=payload.room_id, person_id="unknown",
            action=models.AccessAction.DENIED, note="未找到匹配的门禁凭证",
        )
        db.add(log)
        db.commit()
        db.refresh(log)
        return log

    today = date.today()
    valid = cred.status == models.CredentialStatus.ACTIVE
    if cred.valid_from and today < cred.valid_from:
        valid = False
    if cred.valid_to and today > cred.valid_to:
        valid = False

    action = models.AccessAction.GRANTED if valid else models.AccessAction.DENIED
    log = models.AccessLog(
        credential_id=cred.id, room_id=cred.room_id, person_id=cred.person_id,
        action=action, note=None if valid else "凭证已失效/不在有效期内",
    )
    db.add(log)
    db.commit()
    db.refresh(log)
    return log


@router.get("/logs", response_model=list[schemas.AccessLogOut])
def list_logs(room_id: str | None = None, person_id: str | None = None,
              db: Session = Depends(get_db)):
    q = db.query(models.AccessLog).order_by(models.AccessLog.occurred_at.desc())
    if room_id:
        q = q.filter(models.AccessLog.room_id == room_id)
    if person_id:
        q = q.filter(models.AccessLog.person_id == person_id)
    return q.limit(500).all()
