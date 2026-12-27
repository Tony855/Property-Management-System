from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app import models, schemas, billing
from app import finance_adjustments
from app.access_control import require_organization_access
from app.resource_scope import require_invoice_access, scope_invoice_query
from app.tenancy import TenantContext, get_tenant_context, get_tenant_db as get_db

router = APIRouter(tags=["账单与支付(现金/USDT)"])


@router.get("/invoices", response_model=list[schemas.InvoiceOut])
def list_invoices(
    room_id: str | None = None,
    organization_id: str | None = None,
    person_id: str | None = None,
    status: models.InvoiceStatus | None = None,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(get_tenant_context),
):
    query = scope_invoice_query(db.query(models.Invoice), context)
    if room_id:
        from app.resource_scope import require_room_access
        require_room_access(db, context, room_id)
        query = query.filter(models.Invoice.room_id == room_id)
    if organization_id:
        require_organization_access(db, context, organization_id)
        query = query.filter(models.Invoice.organization_id == organization_id)
    if person_id:
        from app.resource_scope import require_person_access
        require_person_access(db, context, person_id)
        query = query.filter(models.Invoice.person_id == person_id)
    if status:
        query = query.filter(models.Invoice.status == status)
    return query.order_by(models.Invoice.created_at.desc()).all()


@router.get("/invoices/{invoice_id}", response_model=schemas.InvoiceOut)
def get_invoice(
    invoice_id: str,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(get_tenant_context),
):
    invoice = db.get(models.Invoice, invoice_id)
    if not invoice:
        raise HTTPException(404, "账单不存在")
    require_invoice_access(db, context, invoice)
    return invoice


@router.post("/payments", response_model=schemas.PaymentOut)
def pay_invoice(
    payload: schemas.PaymentCreate,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(get_tenant_context),
):
    invoice = db.get(models.Invoice, payload.invoice_id)
    if not invoice:
        raise HTTPException(404, "账单不存在")
    require_invoice_access(db, context, invoice, write=True)
    try:
        return billing.register_payment(
            db, invoice, payload.amount_usd, payload.method,
            payload.usdt_tx_hash, payload.received_by, payload.note,
            payload.bank_reference)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@router.get("/payments", response_model=list[schemas.PaymentOut])
def list_payments(
    invoice_id: str | None = None,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(get_tenant_context),
):
    query = db.query(models.Payment).join(
        models.Invoice, models.Payment.invoice_id == models.Invoice.id
    )
    invoice_query = scope_invoice_query(db.query(models.Invoice), context)
    allowed_ids = invoice_query.with_entities(models.Invoice.id).subquery()
    query = query.filter(models.Payment.invoice_id.in_(allowed_ids))
    if invoice_id:
        invoice = db.get(models.Invoice, invoice_id)
        if not invoice:
            raise HTTPException(404, "账单不存在")
        require_invoice_access(db, context, invoice)
        query = query.filter(models.Payment.invoice_id == invoice_id)
    return query.order_by(models.Payment.paid_at.desc()).all()


@router.post("/headcount-billing", response_model=schemas.HeadcountBillingOut)
def bill_headcount(
    payload: schemas.HeadcountBillingRequest,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(get_tenant_context),
):
    require_organization_access(db, context, payload.organization_id, write=True)
    organization = db.get(models.Organization, payload.organization_id)
    if not organization:
        raise HTTPException(404, "组织不存在")
    if organization.org_type not in (models.OrgType.COMPANY, models.OrgType.DORMITORY):
        raise HTTPException(400, "仅公司/宿舍类型组织支持按人数收费")
    try:
        return billing.create_headcount_invoice(db, organization, payload.period, payload.due_date)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/payments/{payment_id}/reversals", response_model=schemas.PaymentReversalOut)
def reverse_payment(
    payment_id: str,
    payload: schemas.PaymentReversalCreate,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(get_tenant_context),
):
    payment = db.get(models.Payment, payment_id)
    if payment is None:
        raise HTTPException(status_code=404, detail="支付记录不存在")
    invoice = db.get(models.Invoice, payment.invoice_id)
    if invoice is None:
        raise HTTPException(status_code=404, detail="账单不存在")
    require_invoice_access(db, context, invoice, write=True)
    try:
        return finance_adjustments.reverse_payment(
            db, payment_id, payload.amount_usd, payload.reason, context.user_id
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/payments/{payment_id}/reversals", response_model=list[schemas.PaymentReversalOut])
def list_payment_reversals(
    payment_id: str,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(get_tenant_context),
):
    payment = db.get(models.Payment, payment_id)
    if payment is None:
        raise HTTPException(status_code=404, detail="支付记录不存在")
    invoice = db.get(models.Invoice, payment.invoice_id)
    if invoice is None:
        raise HTTPException(status_code=404, detail="账单不存在")
    require_invoice_access(db, context, invoice)
    return db.query(models.PaymentReversal).filter(
        models.PaymentReversal.payment_id == payment_id
    ).order_by(models.PaymentReversal.created_at.asc()).all()


@router.post("/invoices/{invoice_id}/adjustments", response_model=schemas.InvoiceAdjustmentOut)
def adjust_invoice(
    invoice_id: str,
    payload: schemas.InvoiceAdjustmentCreate,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(get_tenant_context),
):
    invoice = db.get(models.Invoice, invoice_id)
    if invoice is None:
        raise HTTPException(status_code=404, detail="账单不存在")
    require_invoice_access(db, context, invoice, write=True)
    try:
        return finance_adjustments.adjust_invoice(
            db, invoice_id, payload.adjustment_type, payload.amount_usd,
            payload.reason, context.user_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/invoices/{invoice_id}/adjustments", response_model=list[schemas.InvoiceAdjustmentOut])
def list_invoice_adjustments(
    invoice_id: str,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(get_tenant_context),
):
    invoice = db.get(models.Invoice, invoice_id)
    if invoice is None:
        raise HTTPException(status_code=404, detail="账单不存在")
    require_invoice_access(db, context, invoice)
    return db.query(models.InvoiceAdjustment).filter(
        models.InvoiceAdjustment.invoice_id == invoice_id
    ).order_by(models.InvoiceAdjustment.created_at.asc()).all()
