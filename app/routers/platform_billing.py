"""Super-admin APIs for platform SaaS subscriptions and manual payment review."""
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.platform_billing import decide_payment, money, record_payment, transition_subscription, run_subscription_lifecycle
from app.platform_models import (
    PlatformAuditLog, PlatformInvoice, PlatformPayment, PlatformSubscription,
    PlatformTenant, SubscriptionPlan,
)
from app.tenancy import TenantContext, get_tenant_context, platform_session

router = APIRouter(prefix="/platform/billing", tags=["平台 SaaS 订阅计费"])


def get_platform_db():
    db = platform_session()
    try:
        yield db
    finally:
        db.close()


def require_super_admin(context: TenantContext):
    if not context.is_platform_super_admin:
        raise HTTPException(status_code=403, detail="仅平台超级管理员可以执行此操作")


class PlanCreate(BaseModel):
    code: str = Field(min_length=2, max_length=40, pattern=r"^[A-Z0-9_-]+$")
    name: str = Field(min_length=2, max_length=100)
    monthly_price: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    annual_discount_percent: Decimal = Field(default=Decimal("10"), ge=0, le=50)
    max_units: int = Field(gt=0)
    max_buildings: int = Field(default=0, ge=0)
    max_users: int = Field(default=0, ge=0)
    max_devices: int = Field(default=0, ge=0)
    is_active: bool = True


class SubscriptionCreate(BaseModel):
    plan_id: str = Field(min_length=1, max_length=36)
    billing_cycle: str = Field(default="MONTHLY", pattern="^(MONTHLY|ANNUAL)$")
    trial_days: int = Field(default=0, ge=0, le=90)


class StateChange(BaseModel):
    status: str = Field(pattern="^(TRIAL|ACTIVE|PAST_DUE|GRACE_PERIOD|SUSPENDED|CANCELLED)$")
    reason: str = Field(default="", max_length=500)


class InvoiceCreate(BaseModel):
    period_start: date
    period_end: date
    due_date: date
    description: str = Field(default="SaaS subscription", max_length=240)


class PaymentCreate(BaseModel):
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    method: str = Field(min_length=2, max_length=32)
    reference: str = Field(default="", max_length=160)
    idempotency_key: str = Field(min_length=8, max_length=128)


class PaymentDecision(BaseModel):
    reason: str = Field(default="", max_length=500)


@router.get("/plans")
def list_plans(context: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_platform_db)):
    require_super_admin(context)
    return db.query(SubscriptionPlan).order_by(SubscriptionPlan.monthly_price).all()


@router.post("/plans", status_code=201)
def create_plan(payload: PlanCreate, context: TenantContext = Depends(get_tenant_context),
                db: Session = Depends(get_platform_db)):
    require_super_admin(context)
    plan = SubscriptionPlan(id=uuid.uuid4().hex, **payload.model_dump())
    db.add(plan)
    db.add(PlatformAuditLog(
        id=uuid.uuid4().hex, actor_user_id=context.user_id, tenant_id=None,
        action="SUBSCRIPTION_PLAN_CREATED", entity_type="plan", entity_id=plan.id,
        previous_state=None, new_state="ACTIVE" if plan.is_active else "INACTIVE",
        details={"code": plan.code, "monthly_price": str(plan.monthly_price), "max_units": plan.max_units},
    ))
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(plan)
    return plan


@router.patch("/plans/{plan_id}")
def update_plan(plan_id: str, payload: PlanCreate, context: TenantContext = Depends(get_tenant_context),
                db: Session = Depends(get_platform_db)):
    require_super_admin(context)
    plan = db.get(SubscriptionPlan, plan_id)
    if not plan:
        raise HTTPException(404, "订阅套餐不存在")
    previous = {"is_active": plan.is_active, "monthly_price": str(plan.monthly_price)}
    for key, value in payload.model_dump().items():
        setattr(plan, key, value)
    db.add(PlatformAuditLog(
        id=uuid.uuid4().hex, actor_user_id=context.user_id, tenant_id=None,
        action="SUBSCRIPTION_PLAN_UPDATED", entity_type="plan", entity_id=plan.id,
        previous_state="ACTIVE" if previous["is_active"] else "INACTIVE",
        new_state="ACTIVE" if plan.is_active else "INACTIVE",
        details={"previous": previous, "monthly_price": str(plan.monthly_price), "max_units": plan.max_units},
    ))
    db.commit()
    db.refresh(plan)
    return plan


@router.post("/tenants/{tenant_id}/subscription", status_code=201)
def create_subscription(tenant_id: str, payload: SubscriptionCreate,
                        context: TenantContext = Depends(get_tenant_context),
                        db: Session = Depends(get_platform_db)):
    require_super_admin(context)
    tenant = db.get(PlatformTenant, tenant_id)
    plan = db.get(SubscriptionPlan, payload.plan_id)
    if not tenant or not plan or not plan.is_active:
        raise HTTPException(404, "租户或有效套餐不存在")
    existing = db.query(PlatformSubscription).filter(
        PlatformSubscription.tenant_id == tenant_id,
        PlatformSubscription.status != "CANCELLED",
    ).first()
    if existing:
        raise HTTPException(409, "该租户已有未取消的订阅")
    now = datetime.now(timezone.utc)
    status = "TRIAL" if payload.trial_days else "ACTIVE"
    sub = PlatformSubscription(
        id=uuid.uuid4().hex, tenant_id=tenant_id, plan_id=plan.id,
        status=status, billing_cycle=payload.billing_cycle,
        started_at=now, current_period_start=now.date(),
        current_period_end=(now + timedelta(days=payload.trial_days or (365 if payload.billing_cycle == "ANNUAL" else 30))).date(),
        grace_days=7,
    )
    db.add(sub)
    db.add(PlatformAuditLog(
        id=uuid.uuid4().hex, actor_user_id=context.user_id, tenant_id=tenant_id,
        action="SUBSCRIPTION_CREATED", entity_type="subscription", entity_id=sub.id,
        previous_state=None, new_state=status, details={"plan_id": plan.id},
    ))
    db.commit()
    db.refresh(sub)
    return sub


@router.get("/tenants/{tenant_id}/subscription")
def get_subscription(tenant_id: str, context: TenantContext = Depends(get_tenant_context),
                     db: Session = Depends(get_platform_db)):
    require_super_admin(context)
    return db.query(PlatformSubscription).filter_by(tenant_id=tenant_id).order_by(
        PlatformSubscription.created_at.desc()
    ).first()


@router.post("/subscriptions/{subscription_id}/state")
def change_subscription_state(subscription_id: str, payload: StateChange,
                              context: TenantContext = Depends(get_tenant_context),
                              db: Session = Depends(get_platform_db)):
    require_super_admin(context)
    sub = db.get(PlatformSubscription, subscription_id)
    if not sub:
        raise HTTPException(404, "订阅不存在")
    try:
        transition_subscription(db, sub, payload.status, context.user_id, payload.reason)
        db.commit()
    except ValueError as exc:
        db.rollback()
        raise HTTPException(409, str(exc)) from exc
    db.refresh(sub)
    return sub


@router.post("/subscriptions/{subscription_id}/invoices", status_code=201)
def create_invoice(subscription_id: str, payload: InvoiceCreate,
                   context: TenantContext = Depends(get_tenant_context),
                   db: Session = Depends(get_platform_db)):
    require_super_admin(context)
    sub = db.get(PlatformSubscription, subscription_id)
    if not sub:
        raise HTTPException(404, "订阅不存在")
    if payload.period_end <= payload.period_start or payload.due_date < payload.period_start:
        raise HTTPException(422, "账单周期或到期日无效")
    duplicate = db.query(PlatformInvoice).filter_by(
        subscription_id=sub.id, period_start=payload.period_start, period_end=payload.period_end
    ).first()
    if duplicate:
        raise HTTPException(409, "该订阅周期账单已存在")
    plan = db.get(SubscriptionPlan, sub.plan_id)
    price = plan.monthly_price if sub.billing_cycle == "MONTHLY" else (
        plan.monthly_price * Decimal("12") * (Decimal("1") - plan.annual_discount_percent / Decimal("100"))
    )
    invoice = PlatformInvoice(
        id=uuid.uuid4().hex, tenant_id=sub.tenant_id, subscription_id=sub.id,
        period_start=payload.period_start, period_end=payload.period_end,
        due_date=payload.due_date, description=payload.description,
        total_amount=money(price), amount_paid=Decimal("0.00"), status="OPEN",
    )
    db.add(invoice)
    db.add(PlatformAuditLog(
        id=uuid.uuid4().hex, actor_user_id=context.user_id, tenant_id=sub.tenant_id,
        action="PLATFORM_INVOICE_CREATED", entity_type="invoice", entity_id=invoice.id,
        previous_state=None, new_state="OPEN", details={"amount": str(invoice.total_amount)},
    ))
    db.commit()
    db.refresh(invoice)
    return invoice


@router.get("/my/subscription")
def get_my_subscription(context: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_platform_db)):
    return db.query(PlatformSubscription).filter_by(tenant_id=context.tenant_id).order_by(
        PlatformSubscription.created_at.desc()
    ).first()


@router.get("/my/invoices")
def get_my_invoices(context: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_platform_db)):
    return db.query(PlatformInvoice).filter_by(tenant_id=context.tenant_id).order_by(
        PlatformInvoice.created_at.desc()
    ).limit(200).all()


@router.get("/invoices")
def list_invoices(tenant_id: str | None = None, context: TenantContext = Depends(get_tenant_context),
                  db: Session = Depends(get_platform_db)):
    require_super_admin(context)
    query = db.query(PlatformInvoice)
    if tenant_id:
        query = query.filter(PlatformInvoice.tenant_id == tenant_id)
    return query.order_by(PlatformInvoice.created_at.desc()).limit(500).all()


@router.post("/invoices/{invoice_id}/payments", status_code=201)
def submit_payment(invoice_id: str, payload: PaymentCreate,
                  context: TenantContext = Depends(get_tenant_context),
                  db: Session = Depends(get_platform_db)):
    invoice = db.get(PlatformInvoice, invoice_id)
    if not invoice:
        raise HTTPException(404, "平台账单不存在")
    if context.is_platform_super_admin:
        pass
    elif context.tenant_id != invoice.tenant_id or context.tenant_role not in {"TENANT_OWNER", "TENANT_ADMIN"}:
        raise HTTPException(403, "无权为该租户提交平台订阅付款")
    try:
        payment = record_payment(db, invoice, payload.amount, payload.method, payload.reference,
                                 payload.idempotency_key, context.user_id)
        db.commit()
    except ValueError as exc:
        db.rollback()
        raise HTTPException(409, str(exc)) from exc
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "重复付款请求：幂等键已使用") from exc
    except Exception:
        db.rollback()
        raise
    db.refresh(payment)
    return payment


@router.post("/payments/{payment_id}/approve")
def approve_payment(payment_id: str, payload: PaymentDecision,
                    context: TenantContext = Depends(get_tenant_context),
                    db: Session = Depends(get_platform_db)):
    require_super_admin(context)
    payment = db.get(PlatformPayment, payment_id)
    if not payment:
        raise HTTPException(404, "付款记录不存在")
    try:
        decide_payment(db, payment, True, context.user_id, payload.reason)
        db.commit()
    except ValueError as exc:
        db.rollback()
        raise HTTPException(409, str(exc)) from exc
    db.refresh(payment)
    return payment


@router.post("/payments/{payment_id}/reject")
def reject_payment(payment_id: str, payload: PaymentDecision,
                   context: TenantContext = Depends(get_tenant_context),
                   db: Session = Depends(get_platform_db)):
    require_super_admin(context)
    payment = db.get(PlatformPayment, payment_id)
    if not payment:
        raise HTTPException(404, "付款记录不存在")
    try:
        decide_payment(db, payment, False, context.user_id, payload.reason)
        db.commit()
    except ValueError as exc:
        db.rollback()
        raise HTTPException(409, str(exc)) from exc
    db.refresh(payment)
    return payment


@router.post("/lifecycle/run")
def run_lifecycle(context: TenantContext = Depends(get_tenant_context),
                  db: Session = Depends(get_platform_db)):
    """Trigger one idempotent lifecycle sweep; intended for a daily external scheduler."""
    require_super_admin(context)
    result = run_subscription_lifecycle(db, actor_id=context.user_id)
    db.commit()
    return result
