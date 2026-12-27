"""Tenant-scoped bank statement import and human-confirmed payment reconciliation."""
import uuid
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import models
from app.access_control import SecurityAuditEvent, require_organization_access
from app.tenancy import TenantContext, get_tenant_context, get_tenant_db

router = APIRouter(prefix="/finance", tags=["银行流水与支付对账"])


def _reason(value: str) -> str:
    normalized = value.strip()
    if len(normalized) < 3:
        raise HTTPException(status_code=422, detail="操作原因至少需要 3 个有效字符")
    return normalized


def _invoice_organization_id(db: Session, invoice: models.Invoice) -> str | None:
    if invoice.organization_id:
        return invoice.organization_id
    if invoice.room_id:
        room = db.get(models.Room, invoice.room_id)
        building = db.get(models.Building, room.building_id) if room else None
        return building.organization_id if building else None
    return None


def _get_import(db: Session, import_id: str, *, lock: bool = False):
    query = db.query(models.BankStatementImport).filter(models.BankStatementImport.id == import_id)
    if lock:
        query = query.with_for_update()
    record = query.one_or_none()
    if record is None:
        raise HTTPException(status_code=404, detail="银行流水导入记录不存在")
    return record


def _get_line(db: Session, line_id: str, *, lock: bool = False):
    # Always lock the parent import before its line to keep lock ordering
    # consistent with the batch suggestion workflow and avoid deadlocks.
    line = db.query(models.BankStatementLine).filter(
        models.BankStatementLine.id == line_id
    ).one_or_none()
    if line is None:
        raise HTTPException(status_code=404, detail="银行流水明细不存在")
    statement = _get_import(db, line.import_id, lock=lock)
    if lock:
        line = db.query(models.BankStatementLine).filter(
            models.BankStatementLine.id == line_id
        ).with_for_update().one()
    return line, statement


def _audit(db: Session, context: TenantContext, action: str, resource_type: str,
           resource_id: str, details: str) -> None:
    db.add(SecurityAuditEvent(
        id=uuid.uuid4().hex, actor_user_id=context.user_id, action=action,
        resource_type=resource_type, resource_id=resource_id,
        outcome="SUCCESS", details=details[:500],
    ))


def _update_import_status(db: Session, statement: models.BankStatementImport) -> None:
    # SessionLocal disables autoflush; persist pending line status changes before counting.
    db.flush()
    remaining = db.query(models.BankStatementLine.id).filter(
        models.BankStatementLine.import_id == statement.id,
        models.BankStatementLine.reconciliation_status.notin_(("MATCHED", "IGNORED")),
    ).first()
    statement.status = "RECONCILING" if remaining else "COMPLETED"


def _line_out(line: models.BankStatementLine) -> dict:
    return {
        "id": line.id, "import_id": line.import_id, "line_number": line.line_number,
        "transaction_date": line.transaction_date, "amount_usd": line.amount_usd,
        "direction": line.direction, "counterparty": line.counterparty,
        "reference": line.reference, "description": line.description,
        "reconciliation_status": line.reconciliation_status,
        "matched_payment_id": line.matched_payment_id, "matched_by": line.matched_by,
        "matched_at": line.matched_at,
    }


class StatementLineInput(BaseModel):
    line_number: int = Field(gt=0)
    transaction_date: date
    amount_usd: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    direction: Literal["CREDIT", "DEBIT"]
    counterparty: str | None = Field(default=None, max_length=200)
    reference: str | None = Field(default=None, max_length=160)
    description: str | None = Field(default=None, max_length=300)
    raw_payload: dict = Field(default_factory=dict)


class StatementImportCreate(BaseModel):
    organization_id: str = Field(min_length=1, max_length=32)
    source_file_name: str = Field(min_length=1, max_length=255)
    file_sha256: str = Field(pattern="^[0-9a-fA-F]{64}$")
    lines: list[StatementLineInput] = Field(min_length=1, max_length=5000)


class MatchConfirm(BaseModel):
    payment_id: str = Field(min_length=1, max_length=32)
    reason: str = Field(min_length=3, max_length=500)


class MatchReject(BaseModel):
    payment_id: str = Field(min_length=1, max_length=32)
    reason: str = Field(min_length=3, max_length=500)


class LineIgnore(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


@router.post("/bank-statements/import", status_code=201)
def import_bank_statement(payload: StatementImportCreate,
                          db: Session = Depends(get_tenant_db),
                          context: TenantContext = Depends(get_tenant_context)):
    require_organization_access(db, context, payload.organization_id, write=True)
    organization = db.get(models.Organization, payload.organization_id)
    if organization is None:
        raise HTTPException(status_code=404, detail="组织不存在")
    line_numbers = [row.line_number for row in payload.lines]
    if len(line_numbers) != len(set(line_numbers)):
        raise HTTPException(status_code=422, detail="同一流水文件的行号不能重复")
    source_file_name = payload.source_file_name.strip()
    if not source_file_name:
        raise HTTPException(status_code=422, detail="流水文件名不能为空")
    digest = payload.file_sha256.lower()
    duplicate = db.query(models.BankStatementImport.id).filter(
        models.BankStatementImport.organization_id == payload.organization_id,
        models.BankStatementImport.file_sha256 == digest,
    ).first()
    if duplicate:
        raise HTTPException(status_code=409, detail="该银行流水文件已导入，禁止重复导入")

    credits = sum((row.amount_usd for row in payload.lines if row.direction == "CREDIT"), Decimal("0"))
    debits = sum((row.amount_usd for row in payload.lines if row.direction == "DEBIT"), Decimal("0"))
    statement = models.BankStatementImport(
        id=uuid.uuid4().hex, organization_id=payload.organization_id,
        source_file_name=source_file_name, file_sha256=digest,
        currency="USD", row_count=len(payload.lines),
        total_credits_usd=credits, total_debits_usd=debits,
        status="IMPORTED", imported_by=context.user_id,
    )
    try:
        db.add(statement)
        db.flush()
        for row in payload.lines:
            db.add(models.BankStatementLine(
                id=uuid.uuid4().hex, import_id=statement.id,
                line_number=row.line_number, transaction_date=row.transaction_date,
                amount_usd=row.amount_usd, direction=row.direction,
                counterparty=row.counterparty, reference=row.reference,
                description=row.description, raw_payload=row.raw_payload,
                reconciliation_status="UNMATCHED",
            ))
        _audit(db, context, "BANK_STATEMENT_IMPORTED", "bank_statement_import", statement.id,
               f"organization_id={payload.organization_id};rows={len(payload.lines)};sha256={digest}")
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="流水文件或行号重复，导入已整体回滚") from exc
    return {
        "id": statement.id, "organization_id": statement.organization_id,
        "source_file_name": statement.source_file_name, "file_sha256": statement.file_sha256,
        "currency": statement.currency, "row_count": statement.row_count,
        "total_credits_usd": statement.total_credits_usd,
        "total_debits_usd": statement.total_debits_usd, "status": statement.status,
    }


@router.get("/bank-statements")
def list_bank_statement_imports(organization_id: str,
                                limit: int = Query(default=50, ge=1, le=100),
                                offset: int = Query(default=0, ge=0),
                                db: Session = Depends(get_tenant_db),
                                context: TenantContext = Depends(get_tenant_context)):
    require_organization_access(db, context, organization_id)
    query = db.query(models.BankStatementImport).filter(
        models.BankStatementImport.organization_id == organization_id
    )
    total = query.count()
    rows = query.order_by(models.BankStatementImport.imported_at.desc()).offset(offset).limit(limit).all()
    return {"items": [{
        "id": x.id, "organization_id": x.organization_id, "source_file_name": x.source_file_name,
        "file_sha256": x.file_sha256, "currency": x.currency, "row_count": x.row_count,
        "total_credits_usd": x.total_credits_usd, "total_debits_usd": x.total_debits_usd,
        "status": x.status, "imported_by": x.imported_by, "imported_at": x.imported_at,
    } for x in rows], "total": total, "limit": limit, "offset": offset}


@router.get("/bank-statements/{import_id}/lines")
def list_bank_statement_lines(import_id: str,
                              status: str | None = Query(default=None, pattern="^(UNMATCHED|SUGGESTED|MATCHED|IGNORED)$"),
                              limit: int = Query(default=100, ge=1, le=500),
                              offset: int = Query(default=0, ge=0),
                              db: Session = Depends(get_tenant_db),
                              context: TenantContext = Depends(get_tenant_context)):
    statement = _get_import(db, import_id)
    require_organization_access(db, context, statement.organization_id)
    query = db.query(models.BankStatementLine).filter(models.BankStatementLine.import_id == import_id)
    if status:
        query = query.filter(models.BankStatementLine.reconciliation_status == status)
    total = query.count()
    rows = query.order_by(models.BankStatementLine.line_number).offset(offset).limit(limit).all()
    return {"items": [_line_out(x) for x in rows], "total": total, "limit": limit, "offset": offset}


@router.post("/bank-statements/{import_id}/suggest-matches")
def suggest_bank_statement_matches(import_id: str,
                                   db: Session = Depends(get_tenant_db),
                                   context: TenantContext = Depends(get_tenant_context)):
    statement = _get_import(db, import_id, lock=True)
    require_organization_access(db, context, statement.organization_id, write=True)
    lines = db.query(models.BankStatementLine).filter(
        models.BankStatementLine.import_id == statement.id,
        models.BankStatementLine.direction == "CREDIT",
        models.BankStatementLine.reconciliation_status.in_(("UNMATCHED", "SUGGESTED")),
    ).order_by(models.BankStatementLine.line_number).all()
    created = []
    for line in lines:
        line_has_suggestions = False
        start = datetime.combine(line.transaction_date - timedelta(days=3), time.min)
        end = datetime.combine(line.transaction_date + timedelta(days=4), time.min)
        payments = db.query(models.Payment).join(
            models.Invoice, models.Payment.invoice_id == models.Invoice.id
        ).outerjoin(
            models.Room, models.Invoice.room_id == models.Room.id
        ).outerjoin(
            models.Building, models.Room.building_id == models.Building.id
        ).filter(
            models.Payment.amount_usd == line.amount_usd,
            models.Payment.method == models.PaymentMethod.BANK_TRANSFER,
            models.Payment.paid_at >= start,
            models.Payment.paid_at < end,
            or_(
                models.Invoice.organization_id == statement.organization_id,
                and_(
                    models.Invoice.organization_id.is_(None),
                    models.Building.organization_id == statement.organization_id,
                ),
            ),
        ).order_by(models.Payment.paid_at.desc()).limit(100).all()
        for payment in payments:
            invoice = db.get(models.Invoice, payment.invoice_id)
            if invoice is None or _invoice_organization_id(db, invoice) != statement.organization_id:
                continue
            reversed_amount = db.query(func.coalesce(func.sum(models.PaymentReversal.amount_usd), 0)).filter(
                models.PaymentReversal.payment_id == payment.id
            ).scalar()
            if Decimal(str(reversed_amount or 0)) >= Decimal(str(payment.amount_usd)):
                continue
            already_matched = db.query(models.BankStatementLine.id).filter(
                models.BankStatementLine.matched_payment_id == payment.id
            ).first()
            if already_matched:
                continue
            rejected = db.query(models.BankStatementMatchDecision.id).filter(
                models.BankStatementMatchDecision.line_id == line.id,
                models.BankStatementMatchDecision.payment_id == payment.id,
                models.BankStatementMatchDecision.action == "REJECTED",
            ).first()
            if rejected:
                continue
            existing = db.query(models.BankStatementMatchSuggestion.id).filter(
                models.BankStatementMatchSuggestion.line_id == line.id,
                models.BankStatementMatchSuggestion.payment_id == payment.id,
            ).first()
            if existing:
                line_has_suggestions = True
                continue
            date_gap = abs((payment.paid_at.date() - line.transaction_date).days)
            date_score = {0: 20, 1: 15, 2: 10, 3: 5}.get(date_gap, 0)
            reference = (line.reference or "").strip().lower()
            reference_match = bool(reference and reference in {
                payment.id.lower(), invoice.id.lower(),
                (payment.usdt_tx_hash or "").strip().lower(),
                (payment.bank_reference or "").strip().lower(),
            })
            score = min(100, 70 + date_score + (10 if reference_match else 0))
            reasons = [f"金额精确匹配 {line.amount_usd} USD", f"日期相差 {date_gap} 天"]
            if reference_match:
                reasons.append("参考号精确匹配")
            suggestion = models.BankStatementMatchSuggestion(
                id=uuid.uuid4().hex, line_id=line.id, payment_id=payment.id,
                confidence_score=score, match_reason="；".join(reasons),
            )
            db.add(suggestion)
            created.append(suggestion)
            line_has_suggestions = True
        if line_has_suggestions:
            line.reconciliation_status = "SUGGESTED"
        elif line.reconciliation_status == "SUGGESTED":
            line.reconciliation_status = "UNMATCHED"
    _update_import_status(db, statement)
    _audit(db, context, "BANK_STATEMENT_MATCHES_SUGGESTED", "bank_statement_import",
           statement.id, f"new_suggestions={len(created)}")
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="匹配建议发生并发冲突，请刷新后重试") from exc
    return {"import_id": statement.id, "suggestions_created": len(created),
            "suggestions": [{"id": x.id, "line_id": x.line_id, "payment_id": x.payment_id,
                             "confidence_score": x.confidence_score, "match_reason": x.match_reason}
                            for x in created]}


@router.get("/bank-statement-lines/{line_id}/suggestions")
def list_bank_statement_suggestions(line_id: str,
                                    db: Session = Depends(get_tenant_db),
                                    context: TenantContext = Depends(get_tenant_context)):
    line, statement = _get_line(db, line_id)
    require_organization_access(db, context, statement.organization_id)
    suggestions = db.query(models.BankStatementMatchSuggestion).filter(
        models.BankStatementMatchSuggestion.line_id == line.id
    ).order_by(models.BankStatementMatchSuggestion.confidence_score.desc()).all()
    result = []
    for item in suggestions:
        payment = db.get(models.Payment, item.payment_id)
        invoice = db.get(models.Invoice, payment.invoice_id) if payment else None
        latest = db.query(models.BankStatementMatchDecision).filter(
            models.BankStatementMatchDecision.line_id == line.id,
            models.BankStatementMatchDecision.payment_id == item.payment_id,
        ).order_by(models.BankStatementMatchDecision.created_at.desc()).first()
        result.append({
            "id": item.id, "line_id": item.line_id, "payment_id": item.payment_id,
            "invoice_id": invoice.id if invoice else None,
            "confidence_score": item.confidence_score, "match_reason": item.match_reason,
            "latest_decision": latest.action if latest else None,
        })
    return result


@router.post("/bank-statement-lines/{line_id}/confirm")
def confirm_bank_statement_match(line_id: str, payload: MatchConfirm,
                                 db: Session = Depends(get_tenant_db),
                                 context: TenantContext = Depends(get_tenant_context)):
    line, statement = _get_line(db, line_id, lock=True)
    require_organization_access(db, context, statement.organization_id, write=True)
    if line.direction != "CREDIT" or line.reconciliation_status in ("MATCHED", "IGNORED"):
        raise HTTPException(status_code=409, detail="该流水明细不能再进行匹配")
    payment = db.query(models.Payment).filter(
        models.Payment.id == payload.payment_id
    ).with_for_update().one_or_none()
    if payment is None:
        raise HTTPException(status_code=404, detail="支付记录不存在")
    if payment.method != models.PaymentMethod.BANK_TRANSFER:
        raise HTTPException(status_code=409, detail="只有银行转账支付可以与银行流水匹配")
    invoice = db.get(models.Invoice, payment.invoice_id)
    if invoice is None or _invoice_organization_id(db, invoice) != statement.organization_id:
        raise HTTPException(status_code=404, detail="支付记录不存在")
    if Decimal(str(payment.amount_usd)).quantize(Decimal("0.01")) != Decimal(str(line.amount_usd)).quantize(Decimal("0.01")):
        raise HTTPException(status_code=409, detail="流水金额与支付金额不一致")
    already_matched = db.query(models.BankStatementLine.id).filter(
        models.BankStatementLine.matched_payment_id == payment.id
    ).first()
    if already_matched:
        raise HTTPException(status_code=409, detail="该支付记录已经与其他银行流水匹配")
    reversed_amount = db.query(func.coalesce(func.sum(models.PaymentReversal.amount_usd), 0)).filter(
        models.PaymentReversal.payment_id == payment.id
    ).scalar()
    if Decimal(str(reversed_amount or 0)) >= Decimal(str(payment.amount_usd)):
        raise HTTPException(status_code=409, detail="已全额冲正的支付记录不能进行银行对账")
    line.matched_payment_id = payment.id
    line.reconciliation_status = "MATCHED"
    line.matched_by = context.user_id
    line.matched_at = datetime.now(timezone.utc)
    db.add(models.BankStatementMatchDecision(
        id=uuid.uuid4().hex, line_id=line.id, payment_id=payment.id,
        action="CONFIRMED", reason=_reason(payload.reason), actor_id=context.user_id,
    ))
    _update_import_status(db, statement)
    _audit(db, context, "BANK_STATEMENT_MATCH_CONFIRMED", "bank_statement_line", line.id,
           f"payment_id={payment.id};amount_usd={line.amount_usd}")
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="该支付或流水已被并发匹配") from exc
    return {"line_id": line.id, "payment_id": payment.id,
            "reconciliation_status": line.reconciliation_status,
            "invoice_status_unchanged": True}


@router.post("/bank-statement-lines/{line_id}/reject")
def reject_bank_statement_suggestion(line_id: str, payload: MatchReject,
                                     db: Session = Depends(get_tenant_db),
                                     context: TenantContext = Depends(get_tenant_context)):
    line, statement = _get_line(db, line_id, lock=True)
    require_organization_access(db, context, statement.organization_id, write=True)
    if line.reconciliation_status in ("MATCHED", "IGNORED"):
        raise HTTPException(status_code=409, detail="该流水明细已完成处理")
    suggestion = db.query(models.BankStatementMatchSuggestion.id).filter(
        models.BankStatementMatchSuggestion.line_id == line.id,
        models.BankStatementMatchSuggestion.payment_id == payload.payment_id,
    ).first()
    if not suggestion:
        raise HTTPException(status_code=404, detail="该支付记录不是此流水的匹配建议")
    prior_rejection = db.query(models.BankStatementMatchDecision.id).filter(
        models.BankStatementMatchDecision.line_id == line.id,
        models.BankStatementMatchDecision.payment_id == payload.payment_id,
        models.BankStatementMatchDecision.action == "REJECTED",
    ).first()
    if prior_rejection:
        raise HTTPException(status_code=409, detail="该匹配建议已经被拒绝")
    db.add(models.BankStatementMatchDecision(
        id=uuid.uuid4().hex, line_id=line.id, payment_id=payload.payment_id,
        action="REJECTED", reason=_reason(payload.reason), actor_id=context.user_id,
    ))
    db.flush()
    rejected_payment_ids = db.query(models.BankStatementMatchDecision.payment_id).filter(
        models.BankStatementMatchDecision.line_id == line.id,
        models.BankStatementMatchDecision.action == "REJECTED",
    )
    remaining = db.query(models.BankStatementMatchSuggestion.id).filter(
        models.BankStatementMatchSuggestion.line_id == line.id,
        ~models.BankStatementMatchSuggestion.payment_id.in_(rejected_payment_ids),
    ).first()
    line.reconciliation_status = "SUGGESTED" if remaining else "UNMATCHED"
    _update_import_status(db, statement)
    _audit(db, context, "BANK_STATEMENT_MATCH_REJECTED", "bank_statement_line", line.id,
           f"payment_id={payload.payment_id};reason={_reason(payload.reason)}")
    db.commit()
    return {"line_id": line.id, "reconciliation_status": line.reconciliation_status}


@router.post("/bank-statement-lines/{line_id}/ignore")
def ignore_bank_statement_line(line_id: str, payload: LineIgnore,
                               db: Session = Depends(get_tenant_db),
                               context: TenantContext = Depends(get_tenant_context)):
    line, statement = _get_line(db, line_id, lock=True)
    require_organization_access(db, context, statement.organization_id, write=True)
    if line.reconciliation_status == "MATCHED":
        raise HTTPException(status_code=409, detail="已匹配流水不能忽略")
    if line.reconciliation_status == "IGNORED":
        raise HTTPException(status_code=409, detail="流水已忽略")
    line.reconciliation_status = "IGNORED"
    db.add(models.BankStatementMatchDecision(
        id=uuid.uuid4().hex, line_id=line.id, payment_id=None,
        action="IGNORED", reason=_reason(payload.reason), actor_id=context.user_id,
    ))
    _update_import_status(db, statement)
    _audit(db, context, "BANK_STATEMENT_LINE_IGNORED", "bank_statement_line", line.id,
           _reason(payload.reason))
    db.commit()
    return {"line_id": line.id, "reconciliation_status": line.reconciliation_status}


@router.get("/bank-statements/{import_id}/suggestions")
def list_import_suggestions(import_id: str,
                            line_ids: list[str] = Query(default=[]),
                            db: Session = Depends(get_tenant_db),
                            context: TenantContext = Depends(get_tenant_context)):
    statement = _get_import(db, import_id)
    require_organization_access(db, context, statement.organization_id)
    if not line_ids:
        raise HTTPException(status_code=422, detail="必须指定当前页的流水 ID")
    if len(line_ids) > 100:
        raise HTTPException(status_code=422, detail="一次最多查询 100 条流水的匹配建议")
    query = db.query(
        models.BankStatementMatchSuggestion, models.Payment.invoice_id
    ).join(
        models.BankStatementLine,
        models.BankStatementMatchSuggestion.line_id == models.BankStatementLine.id,
    ).join(
        models.Payment,
        models.BankStatementMatchSuggestion.payment_id == models.Payment.id,
    ).filter(models.BankStatementLine.import_id == import_id)
    if line_ids:
        query = query.filter(models.BankStatementLine.id.in_(line_ids))
    rows = query.order_by(
        models.BankStatementLine.line_number,
        models.BankStatementMatchSuggestion.confidence_score.desc(),
    ).all()
    relevant_line_ids = list({item.line_id for item, _ in rows})
    latest_decisions = {}
    if relevant_line_ids:
        decisions = db.query(models.BankStatementMatchDecision).filter(
            models.BankStatementMatchDecision.line_id.in_(relevant_line_ids)
        ).order_by(models.BankStatementMatchDecision.created_at.asc()).all()
        for decision in decisions:
            latest_decisions[(decision.line_id, decision.payment_id)] = decision.action
    return [{
        "id": item.id, "line_id": item.line_id, "payment_id": item.payment_id,
        "invoice_id": invoice_id, "confidence_score": item.confidence_score,
        "match_reason": item.match_reason,
        "latest_decision": latest_decisions.get((item.line_id, item.payment_id)),
    } for item, invoice_id in rows]
