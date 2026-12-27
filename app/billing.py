"""
核心业务逻辑:水电计费、宽带预付费续费、按人数收费、租金账单生成、支付登记。
所有金额均为 USD。
"""
from datetime import date, timedelta
from decimal import Decimal

from dateutil.relativedelta import relativedelta
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import models


def round2(value) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"))


def D(value) -> Decimal:
    """安全转换为 Decimal,避免 Decimal/float 混合运算报错"""
    return Decimal(str(value))


# --------------------------------------------------------------------------
# 水电计费
# --------------------------------------------------------------------------

def create_utility_reading(db: Session, meter: models.UtilityMeter, reading_date: date,
                            reading_value: Decimal) -> models.UtilityReading:
    """Serialize meter readings and invoice creation in one transaction."""
    try:
        locked_meter = db.query(models.UtilityMeter).filter(
            models.UtilityMeter.id == meter.id
        ).with_for_update().populate_existing().one_or_none()
        if locked_meter is None:
            raise ValueError("水电表不存在")

        latest = db.query(models.UtilityReading).filter(
            models.UtilityReading.meter_id == locked_meter.id
        ).order_by(
            models.UtilityReading.reading_date.desc(),
            models.UtilityReading.id.desc(),
        ).first()

        previous_date = latest.reading_date if latest else None
        previous_value = D(latest.reading_value if latest else locked_meter.last_reading)
        current_value = D(reading_value)
        if previous_date is not None and reading_date <= previous_date:
            raise ValueError("抄表日期必须晚于该水电表最近一次抄表日期")
        if current_value < previous_value:
            raise ValueError("本次抄表读数不能小于最近一次有效读数")
        if current_value < 0:
            raise ValueError("抄表读数不能为负数")

        consumption = current_value - previous_value
        amount = round2(consumption * D(locked_meter.unit_price))
        reading = models.UtilityReading(
            meter_id=locked_meter.id,
            reading_date=reading_date,
            reading_value=current_value,
            consumption=consumption,
            amount=amount,
        )
        invoice = models.Invoice(
            invoice_type=models.InvoiceType.WATER if locked_meter.meter_type == models.MeterType.WATER
            else models.InvoiceType.ELECTRICITY,
            room_id=locked_meter.room_id,
            period=reading_date.strftime("%Y-%m"),
            description=f"{locked_meter.meter_type.value} 用量 {consumption} 单价 ${locked_meter.unit_price}",
            amount_usd=amount,
            due_date=reading_date + timedelta(days=15),
        )
        db.add(reading)
        db.add(invoice)
        db.flush()
        reading.invoice_id = invoice.id
        locked_meter.last_reading = current_value
        db.commit()
        db.refresh(reading)
        return reading
    except Exception:
        db.rollback()
        raise


# --------------------------------------------------------------------------
# 宽带预付费(按带宽包月)
# --------------------------------------------------------------------------

def subscribe_broadband(db: Session, room_id: str, plan_id: str, start_date: date) -> models.BroadbandSubscription:
    sub = models.BroadbandSubscription(
        room_id=room_id,
        plan_id=plan_id,
        start_date=start_date,
        paid_until=start_date,  # 尚未支付任何月份,需立即续费
        is_active=False,
    )
    db.add(sub)
    db.commit()
    db.refresh(sub)
    return sub


def renew_broadband(db: Session, sub: models.BroadbandSubscription, months: int) -> models.Invoice:
    """Create an unpaid renewal invoice; activation occurs only after full payment."""
    if months < 1:
        raise ValueError("续费月数必须 >= 1")
    plan = sub.plan
    amount = round2(D(plan.monthly_price) * months)
    invoice = models.Invoice(
        invoice_type=models.InvoiceType.BROADBAND,
        room_id=sub.room_id,
        period=sub.paid_until.strftime("%Y-%m"),
        description=f"宽带续费 {plan.name}({plan.bandwidth_mbps}Mbps) x {months} 月",
        amount_usd=amount,
        due_date=sub.paid_until,
        broadband_subscription_id=sub.id,
        broadband_service_months=months,
    )
    db.add(invoice)
    db.commit()
    db.refresh(invoice)
    return invoice


def check_broadband_expired(sub: models.BroadbandSubscription) -> bool:
    return sub.paid_until < date.today()


# --------------------------------------------------------------------------
# 租金账单
# --------------------------------------------------------------------------

def create_rent_invoice(db: Session, contract: models.Contract, period: str,
                         due_date: date = None) -> models.Invoice:
    invoice = models.Invoice(
        invoice_type=models.InvoiceType.RENT,
        room_id=contract.room_id,
        person_id=contract.person_id,
        period=period,
        description=f"房租 {period}",
        amount_usd=round2(contract.monthly_rent),
        due_date=due_date,
    )
    db.add(invoice)
    db.commit()
    db.refresh(invoice)
    return invoice


# --------------------------------------------------------------------------
# 按人数收费(公司 / 宿舍)
# --------------------------------------------------------------------------

def create_headcount_invoice(db: Session, organization: models.Organization, period: str,
                              due_date: date = None) -> models.HeadcountBillingRecord:
    existing = db.query(models.HeadcountBillingRecord).filter(
        models.HeadcountBillingRecord.organization_id == organization.id,
        models.HeadcountBillingRecord.period == period,
    ).one_or_none()
    if existing:
        raise ValueError("该组织本计费周期已生成账单")
    headcount = db.query(models.Person).filter(
        models.Person.organization_id == organization.id,
        models.Person.is_active.is_(True),
    ).count()

    amount = round2(D(organization.price_per_person) * headcount)

    invoice = models.Invoice(
        invoice_type=models.InvoiceType.HEADCOUNT,
        organization_id=organization.id,
        period=period,
        description=f"{organization.name} {period} 人员管理费,共 {headcount} 人",
        amount_usd=amount,
        due_date=due_date,
    )
    db.add(invoice)
    db.flush()

    record = models.HeadcountBillingRecord(
        organization_id=organization.id,
        period=period,
        headcount=headcount,
        price_per_person=organization.price_per_person,
        amount_usd=amount,
        invoice_id=invoice.id,
    )
    db.add(record)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ValueError("该组织本计费周期已生成账单") from exc
    db.refresh(record)
    return record


# --------------------------------------------------------------------------
# 支付登记(现金 / USDT)
# --------------------------------------------------------------------------

def register_payment(db: Session, invoice: models.Invoice, amount_usd: Decimal,
                      method: models.PaymentMethod, usdt_tx_hash: str = None,
                      received_by: str = None, note: str = None,
                      bank_reference: str = None) -> models.Payment:
    """Lock the invoice row to prevent concurrent overpayment and duplicate settlement."""
    locked_invoice = db.query(models.Invoice).filter(
        models.Invoice.id == invoice.id
    ).with_for_update().populate_existing().one_or_none()
    if locked_invoice is None:
        raise ValueError("账单不存在")
    if locked_invoice.status in (models.InvoiceStatus.PAID, models.InvoiceStatus.VOID):
        raise ValueError("账单已结清或已作废,无法继续支付")
    if method == models.PaymentMethod.USDT and not usdt_tx_hash:
        raise ValueError("USDT 支付必须提供链上交易哈希 usdt_tx_hash")
    if method != models.PaymentMethod.USDT and usdt_tx_hash:
        raise ValueError("只有 USDT 支付可以填写 usdt_tx_hash")
    if method == models.PaymentMethod.BANK_TRANSFER and not (bank_reference and bank_reference.strip()):
        raise ValueError("银行转账必须提供银行流水参考号")
    if method != models.PaymentMethod.BANK_TRANSFER and bank_reference:
        raise ValueError("只有银行转账支付可以填写 bank_reference")
    remaining = D(locked_invoice.amount_usd) - D(locked_invoice.paid_amount_usd)
    amount_usd = D(amount_usd)
    if amount_usd <= 0:
        raise ValueError("支付金额必须大于 0")
    if amount_usd > remaining:
        raise ValueError(f"支付金额(${amount_usd})超过应付余额(${remaining})")
    payment = models.Payment(
        invoice_id=locked_invoice.id, amount_usd=round2(amount_usd), method=method,
        usdt_tx_hash=usdt_tx_hash,
        bank_reference=bank_reference.strip() if bank_reference else None,
        received_by=received_by, note=note,
    )
    db.add(payment)
    try:
        db.flush()
        locked_invoice.paid_amount_usd = round2(D(locked_invoice.paid_amount_usd) + amount_usd)
        if locked_invoice.paid_amount_usd >= locked_invoice.amount_usd:
            locked_invoice.status = models.InvoiceStatus.PAID
            if (locked_invoice.invoice_type == models.InvoiceType.BROADBAND
                    and locked_invoice.broadband_subscription_id
                    and locked_invoice.broadband_service_months):
                sub = db.query(models.BroadbandSubscription).filter(
                    models.BroadbandSubscription.id == locked_invoice.broadband_subscription_id
                ).with_for_update().one()
                base = sub.paid_until if sub.paid_until >= date.today() else date.today()
                sub.paid_until = base + relativedelta(months=locked_invoice.broadband_service_months)
                sub.is_active = True
        else:
            locked_invoice.status = models.InvoiceStatus.PARTIALLY_PAID
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if method == models.PaymentMethod.USDT:
            raise ValueError("该 USDT 交易哈希已登记，禁止重复入账") from exc
        raise
    db.refresh(payment)
    return payment
