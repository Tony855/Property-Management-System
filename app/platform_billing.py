"""Platform SaaS subscription billing domain services.

All records in this module belong to platform_control_db, never a tenant database.
"""
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.platform_models import (
    PlatformAuditLog, PlatformInvoice, PlatformPayment, PlatformSubscription,
    SubscriptionPlan,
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
