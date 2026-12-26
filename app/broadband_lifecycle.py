"""Transactional lifecycle helpers for prepaid broadband subscriptions."""
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models
from app.billing import round2, D


def renew_broadband_idempotent(
    db: Session, subscription_id: str, months: int
) -> models.Invoice:
    """Return the existing pending renewal or create exactly one pending invoice."""
    if months < 1:
        raise ValueError("续费月数必须 >= 1")

    try:
        sub = db.query(models.BroadbandSubscription).filter(
            models.BroadbandSubscription.id == subscription_id
        ).with_for_update().populate_existing().one_or_none()
        if sub is None:
            raise ValueError("宽带订阅不存在")

        pending = db.query(models.Invoice).filter(
            models.Invoice.broadband_subscription_id == sub.id,
            models.Invoice.invoice_type == models.InvoiceType.BROADBAND,
            models.Invoice.status.in_([
                models.InvoiceStatus.UNPAID,
                models.InvoiceStatus.PARTIALLY_PAID,
            ]),
        ).order_by(models.Invoice.created_at.desc(), models.Invoice.id.desc()).first()

        if pending is not None:
            if pending.broadband_service_months == months:
                db.commit()
                return pending
            raise ValueError("该宽带订阅已有待支付续费账单，请先完成或处理现有账单")

        plan = db.get(models.BroadbandPlan, sub.plan_id)
        if plan is None:
            raise ValueError("宽带套餐不存在")
        amount = round2(D(plan.monthly_price) * months)
        service_start = max(sub.paid_until, date.today())
        invoice = models.Invoice(
            invoice_type=models.InvoiceType.BROADBAND,
            room_id=sub.room_id,
            period=service_start.strftime("%Y-%m"),
            description=f"宽带续费 {plan.name}({plan.bandwidth_mbps}Mbps) x {months} 月",
            amount_usd=amount,
            due_date=service_start,
            broadband_subscription_id=sub.id,
            broadband_service_months=months,
        )
        db.add(invoice)
        db.commit()
        db.refresh(invoice)
        return invoice
    except Exception:
        db.rollback()
        raise


def expire_broadband_subscriptions(db: Session, as_of: date | None = None) -> int:
    """Persist suspension for subscriptions whose prepaid period has ended.

    This is an explicit scheduler/operations entry point. Status GET handlers
    must remain read-only and must not call this function.
    """
    cutoff = as_of or date.today()
    try:
        expired = db.execute(
            select(models.BroadbandSubscription)
            .where(
                models.BroadbandSubscription.is_active.is_(True),
                models.BroadbandSubscription.paid_until < cutoff,
            )
            .with_for_update()
        ).scalars().all()
        for subscription in expired:
            subscription.is_active = False
        db.commit()
        return len(expired)
    except Exception:
        db.rollback()
        raise
