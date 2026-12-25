from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app import models, schemas, billing
from app.tenancy import get_tenant_db as get_db

router = APIRouter(tags=["账单与支付(现金/USDT)"])


@router.get("/invoices", response_model=list[schemas.InvoiceOut])
def list_invoices(room_id: str | None = None, organization_id: str | None = None,
                   person_id: str | None = None, status: models.InvoiceStatus | None = None,
                   db: Session = Depends(get_db)):
    q = db.query(models.Invoice)
    if room_id:
        q = q.filter(models.Invoice.room_id == room_id)
    if organization_id:
        q = q.filter(models.Invoice.organization_id == organization_id)
    if person_id:
        q = q.filter(models.Invoice.person_id == person_id)
    if status:
        q = q.filter(models.Invoice.status == status)
    return q.order_by(models.Invoice.created_at.desc()).all()


@router.get("/invoices/{invoice_id}", response_model=schemas.InvoiceOut)
def get_invoice(invoice_id: str, db: Session = Depends(get_db)):
    inv = db.get(models.Invoice, invoice_id)
    if not inv:
        raise HTTPException(404, "账单不存在")
    return inv


@router.post("/payments", response_model=schemas.PaymentOut)
def pay_invoice(payload: schemas.PaymentCreate, db: Session = Depends(get_db)):
    invoice = db.get(models.Invoice, payload.invoice_id)
    if not invoice:
        raise HTTPException(404, "账单不存在")
    try:
        return billing.register_payment(
            db, invoice, payload.amount_usd, payload.method,
            payload.usdt_tx_hash, payload.received_by, payload.note)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("/payments", response_model=list[schemas.PaymentOut])
def list_payments(invoice_id: str | None = None, db: Session = Depends(get_db)):
    q = db.query(models.Payment)
    if invoice_id:
        q = q.filter(models.Payment.invoice_id == invoice_id)
    return q.order_by(models.Payment.paid_at.desc()).all()


@router.post("/headcount-billing", response_model=schemas.HeadcountBillingOut)
def bill_headcount(payload: schemas.HeadcountBillingRequest, db: Session = Depends(get_db)):
    org = db.get(models.Organization, payload.organization_id)
    if not org:
        raise HTTPException(404, "组织不存在")
    if org.org_type not in (models.OrgType.COMPANY, models.OrgType.DORMITORY):
        raise HTTPException(400, "仅公司/宿舍类型组织支持按人数收费")
    try:
        return billing.create_headcount_invoice(db, org, payload.period, payload.due_date)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
