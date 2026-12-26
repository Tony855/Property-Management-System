"""Audited, append-only tenant finance corrections."""
from decimal import Decimal

from sqlalchemy import func
from sqlalchemy.orm import Session

from app import models


def _money(value) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"))


def _reason(value: str) -> str:
    normalized = (value or "").strip()
    if len(normalized) < 3 or len(normalized) > 500:
        raise ValueError("操作原因长度必须为 3 至 500 个字符")
    return normalized


def reverse_payment(db: Session, payment_id: str, amount_usd, reason: str, actor_id: str):
    """Record a partial/full refund without editing or deleting the source payment."""
    payment_ref = db.get(models.Payment, payment_id)
    if payment_ref is None:
        raise ValueError("支付记录不存在")
    invoice = db.query(models.Invoice).filter(
        models.Invoice.id == payment_ref.invoice_id
    ).with_for_update().populate_existing().one_or_none()
    if invoice is None:
        raise ValueError("关联账单不存在")
    payment = db.query(models.Payment).filter(
        models.Payment.id == payment_id
    ).with_for_update().populate_existing().one_or_none()
    if payment is None:
        raise ValueError("支付记录不存在")
    if invoice.invoice_type == models.InvoiceType.BROADBAND:
        raise ValueError("宽带支付退款暂不开放：须先实现服务权益冲回与续费链路核算")
    amount = _money(amount_usd)
    if amount <= 0:
        raise ValueError("冲正金额必须大于 0")
    reversed_total = db.query(func.coalesce(func.sum(
        models.PaymentReversal.amount_usd
    ), 0)).filter(models.PaymentReversal.payment_id == payment.id).scalar()
    remaining = _money(payment.amount_usd) - _money(reversed_total or 0)
    if amount > remaining:
        raise ValueError("冲正金额超过该笔支付尚未冲正的余额")
    if amount > _money(invoice.paid_amount_usd):
        raise ValueError("冲正金额超过账单已入账金额")

    reversal = models.PaymentReversal(
        payment_id=payment.id, invoice_id=invoice.id, amount_usd=amount,
        reason=_reason(reason), actor_id=actor_id,
    )
    db.add(reversal)
    invoice.paid_amount_usd = _money(invoice.paid_amount_usd) - amount
    if invoice.paid_amount_usd >= _money(invoice.amount_usd):
        invoice.status = models.InvoiceStatus.PAID
    elif invoice.paid_amount_usd > 0:
        invoice.status = models.InvoiceStatus.PARTIALLY_PAID
    else:
        invoice.status = models.InvoiceStatus.UNPAID
    db.commit()
    db.refresh(reversal)
    return reversal


def adjust_invoice(db: Session, invoice_id: str, adjustment_type, amount_usd,
                   reason: str, actor_id: str):
    """Change invoice face value through an immutable, attributable adjustment."""
    invoice = db.query(models.Invoice).filter(
        models.Invoice.id == invoice_id
    ).with_for_update().populate_existing().one_or_none()
    if invoice is None:
        raise ValueError("账单不存在")
    if invoice.status == models.InvoiceStatus.VOID:
        raise ValueError("已作废账单不能调整")
    if invoice.invoice_type == models.InvoiceType.BROADBAND:
        raise ValueError("宽带账单暂不支持人工调整：须先实现服务权益与金额联动")
    amount = _money(amount_usd)
    if amount <= 0:
        raise ValueError("调整金额必须大于 0")
    try:
        kind = models.FinanceAdjustmentType(adjustment_type)
    except ValueError as exc:
        raise ValueError("调整类型必须为 CREDIT 或 DEBIT") from exc
    old_amount = _money(invoice.amount_usd)
    new_amount = old_amount - amount if kind == models.FinanceAdjustmentType.CREDIT else old_amount + amount
    if new_amount < _money(invoice.paid_amount_usd):
        raise ValueError("减免后账单金额不能低于已入账金额；请先按退款流程冲正支付")
    if new_amount < 0:
        raise ValueError("调整后账单金额不能为负数")
    adjustment = models.InvoiceAdjustment(
        invoice_id=invoice.id, adjustment_type=kind, amount_usd=amount,
        reason=_reason(reason), actor_id=actor_id,
        previous_amount_usd=old_amount, new_amount_usd=new_amount,
    )
    db.add(adjustment)
    invoice.amount_usd = new_amount
    if invoice.paid_amount_usd >= new_amount:
        invoice.status = models.InvoiceStatus.PAID
    elif invoice.paid_amount_usd > 0:
        invoice.status = models.InvoiceStatus.PARTIALLY_PAID
    else:
        invoice.status = models.InvoiceStatus.UNPAID
    db.commit()
    db.refresh(adjustment)
    return adjustment
