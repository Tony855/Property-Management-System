from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app import models, schemas, billing
from app.tenancy import get_tenant_db as get_db

router = APIRouter(prefix="/broadband", tags=["宽带预付费(按带宽包月)"])


@router.post("/plans", response_model=schemas.BroadbandPlanOut)
def create_plan(payload: schemas.BroadbandPlanCreate, db: Session = Depends(get_db)):
    p = models.BroadbandPlan(**payload.model_dump())
    db.add(p)
    db.commit()
    db.refresh(p)
    return p


@router.get("/plans", response_model=list[schemas.BroadbandPlanOut])
def list_plans(db: Session = Depends(get_db)):
    return db.query(models.BroadbandPlan).all()


@router.post("/subscriptions", response_model=schemas.BroadbandSubscriptionOut)
def subscribe(payload: schemas.BroadbandSubscribeRequest, db: Session = Depends(get_db)):
    if not db.get(models.Room, payload.room_id):
        raise HTTPException(404, "房间不存在")
    if not db.get(models.BroadbandPlan, payload.plan_id):
        raise HTTPException(404, "套餐不存在")
    return billing.subscribe_broadband(db, payload.room_id, payload.plan_id, payload.start_date)


@router.get("/subscriptions", response_model=list[schemas.BroadbandSubscriptionOut])
def list_subscriptions(room_id: str | None = None, db: Session = Depends(get_db)):
    q = db.query(models.BroadbandSubscription)
    if room_id:
        q = q.filter(models.BroadbandSubscription.room_id == room_id)
    return q.all()


@router.post("/subscriptions/{sub_id}/renew", response_model=schemas.InvoiceOut)
def renew(sub_id: str, payload: schemas.BroadbandRenewRequest, db: Session = Depends(get_db)):
    sub = db.get(models.BroadbandSubscription, sub_id)
    if not sub:
        raise HTTPException(404, "订阅不存在")
    if payload.months < 1:
        raise HTTPException(400, "续费月数必须 >= 1")
    try:
        return billing.renew_broadband(
            db, sub, payload.months, payload.method,
            payload.usdt_tx_hash, payload.received_by)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("/subscriptions/{sub_id}/status")
def subscription_status(sub_id: str, db: Session = Depends(get_db)):
    sub = db.get(models.BroadbandSubscription, sub_id)
    if not sub:
        raise HTTPException(404, "订阅不存在")
    expired = billing.check_broadband_expired(sub)
    # GET is observational only. Expiry state transitions belong to a scheduled
    # lifecycle job or an explicit command, never to a read request.
    return {"id": sub.id, "paid_until": sub.paid_until,
            "is_active": bool(sub.is_active and not expired), "expired": expired}
