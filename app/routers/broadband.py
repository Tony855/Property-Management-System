from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app import models, schemas, billing
from app.broadband_lifecycle import renew_broadband_idempotent
from app.access_control import ADMIN_ROLES, accessible_organization_ids
from app.resource_scope import require_room_access
from app.tenancy import TenantContext, get_tenant_context, get_tenant_db as get_db

router = APIRouter(prefix="/broadband", tags=["宽带预付费(按带宽包月)"])


def _require_plan_admin(context: TenantContext):
    if context.is_platform_super_admin or context.tenant_role in ADMIN_ROLES:
        return
    raise HTTPException(status_code=403, detail="仅租户所有者或管理员可维护宽带套餐")


@router.post("/plans", response_model=schemas.BroadbandPlanOut)
def create_plan(payload: schemas.BroadbandPlanCreate, db: Session = Depends(get_db),
                context: TenantContext = Depends(get_tenant_context)):
    _require_plan_admin(context)
    plan = models.BroadbandPlan(**payload.model_dump())
    db.add(plan)
    db.commit()
    db.refresh(plan)
    return plan


@router.get("/plans", response_model=list[schemas.BroadbandPlanOut])
def list_plans(db: Session = Depends(get_db)):
    return db.query(models.BroadbandPlan).all()


@router.post("/subscriptions", response_model=schemas.BroadbandSubscriptionOut)
def subscribe(payload: schemas.BroadbandSubscribeRequest, db: Session = Depends(get_db),
              context: TenantContext = Depends(get_tenant_context)):
    require_room_access(db, context, payload.room_id, write=True)
    if not db.get(models.BroadbandPlan, payload.plan_id):
        raise HTTPException(404, "套餐不存在")
    return billing.subscribe_broadband(db, payload.room_id, payload.plan_id, payload.start_date)


@router.get("/subscriptions", response_model=list[schemas.BroadbandSubscriptionOut])
def list_subscriptions(room_id: str | None = None, db: Session = Depends(get_db),
                       context: TenantContext = Depends(get_tenant_context)):
    query = db.query(models.BroadbandSubscription).join(
        models.Room, models.BroadbandSubscription.room_id == models.Room.id
    ).join(models.Building, models.Room.building_id == models.Building.id)
    allowed = accessible_organization_ids(db, context)
    if allowed is not None:
        query = query.filter(models.Building.organization_id.in_(allowed))
    if room_id:
        require_room_access(db, context, room_id)
        query = query.filter(models.BroadbandSubscription.room_id == room_id)
    return query.all()


@router.post("/subscriptions/{sub_id}/renew", response_model=schemas.InvoiceOut)
def renew(sub_id: str, payload: schemas.BroadbandRenewRequest, db: Session = Depends(get_db),
          context: TenantContext = Depends(get_tenant_context)):
    sub = db.get(models.BroadbandSubscription, sub_id)
    if not sub:
        raise HTTPException(404, "订阅不存在")
    require_room_access(db, context, sub.room_id, write=True)
    if payload.months < 1:
        raise HTTPException(400, "续费月数必须 >= 1")
    try:
        return renew_broadband_idempotent(db, sub.id, payload.months)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/subscriptions/{sub_id}/status")
def subscription_status(sub_id: str, db: Session = Depends(get_db),
                        context: TenantContext = Depends(get_tenant_context)):
    sub = db.get(models.BroadbandSubscription, sub_id)
    if not sub:
        raise HTTPException(404, "订阅不存在")
    require_room_access(db, context, sub.room_id)
    expired = billing.check_broadband_expired(sub)
    # GET is observational only. Expiry transitions belong to a scheduled job or command.
    return {"id": sub.id, "paid_until": sub.paid_until,
            "is_active": bool(sub.is_active and not expired), "expired": expired}
