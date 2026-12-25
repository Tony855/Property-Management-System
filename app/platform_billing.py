"""Platform SaaS subscription billing domain services.

All records in this module belong to platform_control_db, never a tenant database.
"""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.platform_models import (
    PlatformAuditLog, PlatformInvoice, PlatformPayment, PlatformSubscription,
    SubscriptionPlan, PlatformTenant,
)

SUBSCRIPTION_TRANSITIONS = {
    "TRIAL": {"ACTIVE", "CANCELLED"},
    "ACTIVE": {"PAST_DUE", "CANCELLED"},
    "PAST_DUE": {"GRACE_PERIOD", "ACTIVE", "CANCELLED"},
    "GRACE_PERIOD": {"SUSPENDED", "ACTIVE", "CANCELLED"},
    "SUSPENDED": {"ACTIVE", "CANCELLED"},
    "CANCELLED": set(),
}


def money(value) -> Decimal:
    try:
        amount = Decimal(str(value)).quantize(Decimal("0.01"))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError("金额格式无效") from exc
    if not amount.is_finite() or amount <= 0:
        raise ValueError("金额必须大于 0")
    return amount


def transition_subscription(db, subscription, new_status: str, actor_id: str, reason: str = ""):
    old_status = subscription.status
    if new_status not in SUBSCRIPTION_TRANSITIONS.get(old_status, set()):
        raise ValueError(f"不允许订阅状态从 {old_status} 变更为 {new_status}")
    subscription.status = new_status
    if new_status == "GRACE_PERIOD" and subscription.grace_started_at is None:
        subscription.grace_started_at = datetime.now(timezone.utc)
    if new_status in {"ACTIVE", "SUSPENDED"}:
        tenant = db.execute(
            select(PlatformTenant).where(PlatformTenant.id == subscription.tenant_id).with_for_update()
        ).scalar_one_or_none()
        if tenant and tenant.status in {"ACTIVE", "SUSPENDED"}:
            tenant.status = "SUSPENDED" if new_status == "SUSPENDED" else "ACTIVE"
    subscription.updated_at = datetime.now(timezone.utc)
    db.add(PlatformAuditLog(
        id=__import__("uuid").uuid4().hex, actor_user_id=actor_id,
        tenant_id=subscription.tenant_id, action="SUBSCRIPTION_STATUS_CHANGED",
        entity_type="subscription", entity_id=subscription.id,
        previous_state=old_status, new_state=new_status,
        details={"reason": reason[:500]},
    ))
    return subscription


def record_payment(db, invoice: PlatformInvoice, amount, method: str, reference: str,
                   idempotency_key: str, actor_id: str):
    invoice = db.execute(
        select(PlatformInvoice).where(PlatformInvoice.id == invoice.id).with_for_update()
    ).scalar_one()
    value = money(amount)
    if value > invoice.amount_due:
        raise ValueError("付款金额不能超过账单未付金额")
    if invoice.status not in {"OPEN", "OVERDUE"}:
        raise ValueError("当前账单不接受付款")
    if not idempotency_key or len(idempotency_key) > 128:
        raise ValueError("必须提供有效的幂等键")
    payment = PlatformPayment(
        id=__import__("uuid").uuid4().hex, invoice_id=invoice.id,
        tenant_id=invoice.tenant_id, amount=value, method=method,
        reference=(reference or "").strip()[:160] or None,
        idempotency_key=idempotency_key, status="PENDING",
        created_by=actor_id,
    )
    db.add(payment)
    db.flush()
    db.add(PlatformAuditLog(
        id=__import__("uuid").uuid4().hex, actor_user_id=actor_id,
        tenant_id=invoice.tenant_id, action="PAYMENT_SUBMITTED",
        entity_type="payment", entity_id=payment.id,
        previous_state=None, new_state="PENDING",
        details={"invoice_id": invoice.id, "amount": str(value), "method": method},
    ))
    return payment


def decide_payment(db, payment: PlatformPayment, approve: bool, actor_id: str, reason: str = ""):
    payment = db.execute(
        select(PlatformPayment).where(PlatformPayment.id == payment.id).with_for_update()
    ).scalar_one()
    if payment.status != "PENDING":
        raise ValueError("只有待审核付款可以审批")
    invoice = db.execute(
        select(PlatformInvoice).where(PlatformInvoice.id == payment.invoice_id).with_for_update()
    ).scalar_one()
    if approve:
        if payment.amount > invoice.amount_due:
            raise ValueError("审批后付款总额将超过账单金额")
        payment.status = "APPROVED"
        invoice.amount_paid = (invoice.amount_paid or Decimal("0.00")) + payment.amount
        if invoice.amount_paid >= invoice.total_amount:
            invoice.amount_paid = invoice.total_amount
            invoice.status = "PAID"
            invoice.paid_at = datetime.now(timezone.utc)
            subscription = db.execute(
                select(PlatformSubscription).where(
                    PlatformSubscription.id == invoice.subscription_id
                ).with_for_update()
            ).scalar_one()
            subscription.current_period_start = invoice.period_start
            subscription.current_period_end = invoice.period_end
            subscription.grace_started_at = None
            if subscription.status != "ACTIVE":
                transition_subscription(
                    db, subscription, "ACTIVE", actor_id,
                    f"Invoice {invoice.id} fully paid and approved",
                )
        else:
            invoice.status = "OPEN"
    else:
        payment.status = "REJECTED"
        payment.review_reason = reason[:500]
    payment.reviewed_by = actor_id
    payment.reviewed_at = datetime.now(timezone.utc)
    db.add(PlatformAuditLog(
        id=__import__("uuid").uuid4().hex, actor_user_id=actor_id,
        tenant_id=payment.tenant_id, action="PAYMENT_APPROVED" if approve else "PAYMENT_REJECTED",
        entity_type="payment", entity_id=payment.id,
        previous_state="PENDING", new_state=payment.status,
        details={"reason": reason[:500], "invoice_id": invoice.id},
    ))
    return payment


def next_lifecycle_status(subscription, overdue_invoice, now):
    """Return one deterministic lifecycle transition; at most one step per scheduler pass."""
    today = now.date()
    if subscription.status in {"ACTIVE", "TRIAL"}:
        expired_trial = subscription.status == "TRIAL" and subscription.current_period_end < today
        overdue = overdue_invoice is not None and overdue_invoice.due_date < today
        expired_period = subscription.status == "ACTIVE" and subscription.current_period_end < today
        if expired_trial or overdue or expired_period:
            return "PAST_DUE"
    elif subscription.status == "PAST_DUE":
        return "GRACE_PERIOD"
    elif subscription.status == "GRACE_PERIOD":
        started = subscription.grace_started_at
        if started and started + timedelta(days=subscription.grace_days) <= now:
            return "SUSPENDED"
    return None


def run_subscription_lifecycle(db, now=None, actor_id="system"):
    """Idempotent, row-locked lifecycle sweep. Run from a daily scheduler or admin endpoint."""
    now = now or datetime.now(timezone.utc)
    today = now.date()
    subscriptions = db.execute(
        select(PlatformSubscription)
        .where(PlatformSubscription.status.in_(("TRIAL", "ACTIVE", "PAST_DUE", "GRACE_PERIOD")))
        .order_by(PlatformSubscription.id)
        .with_for_update(skip_locked=True)
    ).scalars().all()
    changed = []
    for subscription in subscriptions:
        overdue_invoice = db.execute(
            select(PlatformInvoice)
            .where(
                PlatformInvoice.subscription_id == subscription.id,
                PlatformInvoice.status.in_(("OPEN", "OVERDUE")),
                PlatformInvoice.due_date < today,
            )
            .order_by(PlatformInvoice.due_date)
            .limit(1)
            .with_for_update()
        ).scalar_one_or_none()
        if overdue_invoice and overdue_invoice.status == "OPEN":
            overdue_invoice.status = "OVERDUE"
        target = next_lifecycle_status(subscription, overdue_invoice, now)
        if target:
            old_status = subscription.status
            transition_subscription(
                db, subscription, target, actor_id,
                "Automated subscription lifecycle evaluation",
            )
            changed.append({"subscription_id": subscription.id, "from": old_status, "to": target})
    return {"evaluated": len(subscriptions), "changed": changed, "as_of": now.isoformat()}
