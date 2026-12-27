from datetime import date
from decimal import Decimal
import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app import models
from app.tenancy import TenantContext, enforce_tenant_role, get_tenant_db


def _create_company(client, name):
    response = client.post("/organizations", json={"name": name, "org_type": "company"})
    assert response.status_code == 200, response.text
    return response.json()["id"]


def _tenant_session():
    from app.main import app
    generator = app.dependency_overrides[get_tenant_db]()
    return generator, next(generator)


def _create_invoice(client, organization_id, amount="25.00"):
    generator, db = _tenant_session()
    invoice_id = uuid.uuid4().hex
    try:
        db.add(models.Invoice(
            id=invoice_id, invoice_type=models.InvoiceType.OTHER,
            organization_id=organization_id, period="2026-12",
            description="Finance reconciliation test invoice",
            amount_usd=Decimal(amount), paid_amount_usd=Decimal("0.00"),
            status=models.InvoiceStatus.UNPAID, due_date=date.today(),
        ))
        db.commit()
    finally:
        generator.close()
    payment = client.post("/payments", json={
        "invoice_id": invoice_id, "amount_usd": amount,
        "method": "bank_transfer", "bank_reference": f"BNK-{invoice_id[:12]}", "received_by": "test-cashier",
    })
    assert payment.status_code == 200, payment.text
    return invoice_id, payment.json()


def _import_statement(client, organization_id, lines, digest=None):
    digest = digest or (uuid.uuid4().hex * 2)
    response = client.post("/finance/bank-statements/import", json={
        "organization_id": organization_id,
        "source_file_name": "bank-statement.csv",
        "file_sha256": digest,
        "lines": lines,
    })
    return response, digest


def _credit_line(number=1, amount="25.00", reference=None):
    return {
        "line_number": number, "transaction_date": date.today().isoformat(),
        "amount_usd": amount, "direction": "CREDIT",
        "counterparty": "Customer", "reference": reference,
        "description": "Incoming transfer", "raw_payload": {"bank_row": number},
    }


def test_import_suggest_and_confirm_match_without_mutating_payment_or_invoice(client):
    organization_id = _create_company(client, "Reconciliation Company")
    invoice_id, payment = _create_invoice(client, organization_id)
    response, digest = _import_statement(
        client, organization_id, [_credit_line(reference=payment["bank_reference"]), {
            "line_number": 2, "transaction_date": date.today().isoformat(),
            "amount_usd": "5.00", "direction": "DEBIT",
            "counterparty": "Bank fee", "reference": "FEE-1",
            "description": "Monthly bank fee", "raw_payload": {"bank_row": 2},
        }],
    )
    assert response.status_code == 201, response.text
    statement_id = response.json()["id"]
    assert response.json()["total_credits_usd"] == 25
    assert response.json()["total_debits_usd"] == 5

    suggested = client.post(f"/finance/bank-statements/{statement_id}/suggest-matches")
    assert suggested.status_code == 200, suggested.text
    assert suggested.json()["suggestions_created"] == 1
    line_response = client.get(f"/finance/bank-statements/{statement_id}/lines")
    assert line_response.status_code == 200
    credit = next(x for x in line_response.json()["items"] if x["direction"] == "CREDIT")
    debit = next(x for x in line_response.json()["items"] if x["direction"] == "DEBIT")
    assert credit["reconciliation_status"] == "SUGGESTED"
    assert debit["reconciliation_status"] == "UNMATCHED"

    suggestions = client.get(f"/finance/bank-statement-lines/{credit['id']}/suggestions")
    assert suggestions.status_code == 200
    assert suggestions.json()[0]["payment_id"] == payment["id"]
    assert suggestions.json()[0]["confidence_score"] == 100
    batched = client.get(
        f"/finance/bank-statements/{statement_id}/suggestions",
        params={"line_ids": [credit["id"]]},
    )
    assert batched.status_code == 200
    assert batched.json()[0]["line_id"] == credit["id"]

    confirmed = client.post(f"/finance/bank-statement-lines/{credit['id']}/confirm", json={
        "payment_id": payment["id"], "reason": "核对金额、日期和发票参考号",
    })
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["reconciliation_status"] == "MATCHED"
    assert confirmed.json()["invoice_status_unchanged"] is True

    invoice = client.get(f"/invoices/{invoice_id}")
    assert invoice.status_code == 200
    assert Decimal(str(invoice.json()["paid_amount_usd"])) == Decimal("25.00")
    assert invoice.json()["status"] == "paid"


def test_same_payment_cannot_be_matched_to_two_statement_lines_or_files(client):
    organization_id = _create_company(client, "Duplicate Match Company")
    invoice_id, payment = _create_invoice(client, organization_id)
    first, _ = _import_statement(client, organization_id, [_credit_line(reference=invoice_id)])
    assert first.status_code == 201
    first_id = first.json()["id"]
    lines = client.get(f"/finance/bank-statements/{first_id}/lines").json()["items"]
    line_id = lines[0]["id"]
    confirmed = client.post(f"/finance/bank-statement-lines/{line_id}/confirm", json={
        "payment_id": payment["id"], "reason": "人工核对并确认",
    })
    assert confirmed.status_code == 200

    second, _ = _import_statement(client, organization_id, [_credit_line(reference=invoice_id)])
    assert second.status_code == 201
    second_id = second.json()["id"]
    suggestions = client.post(f"/finance/bank-statements/{second_id}/suggest-matches")
    assert suggestions.status_code == 200
    assert suggestions.json()["suggestions_created"] == 0
    second_line = client.get(f"/finance/bank-statements/{second_id}/lines").json()["items"][0]
    duplicate_match = client.post(f"/finance/bank-statement-lines/{second_line['id']}/confirm", json={
        "payment_id": payment["id"], "reason": "尝试重复匹配",
    })
    assert duplicate_match.status_code == 409


def test_duplicate_statement_file_hash_is_rejected(client):
    organization_id = _create_company(client, "Duplicate File Company")
    digest = uuid.uuid4().hex * 2
    first, _ = _import_statement(client, organization_id, [_credit_line()], digest)
    second, _ = _import_statement(client, organization_id, [_credit_line()], digest)
    assert first.status_code == 201
    assert second.status_code == 409


def test_cross_organization_payment_is_not_suggested_or_confirmable(client):
    first_org = _create_company(client, "Statement Owner")
    other_org = _create_company(client, "Other Company")
    invoice_id, payment = _create_invoice(client, other_org)
    imported, _ = _import_statement(client, first_org, [_credit_line(reference=invoice_id)])
    assert imported.status_code == 201
    statement_id = imported.json()["id"]
    suggestions = client.post(f"/finance/bank-statements/{statement_id}/suggest-matches")
    assert suggestions.status_code == 200
    assert suggestions.json()["suggestions_created"] == 0
    line = client.get(f"/finance/bank-statements/{statement_id}/lines").json()["items"][0]
    confirm = client.post(f"/finance/bank-statement-lines/{line['id']}/confirm", json={
        "payment_id": payment["id"], "reason": "跨组织支付测试",
    })
    assert confirm.status_code == 404


def test_debit_statement_line_can_be_ignored_and_completes_import(client):
    organization_id = _create_company(client, "Debit Only Company")
    imported, _ = _import_statement(client, organization_id, [{
        "line_number": 1, "transaction_date": date.today().isoformat(),
        "amount_usd": "3.50", "direction": "DEBIT",
        "counterparty": "Bank", "reference": "FEE",
        "description": "Service fee", "raw_payload": {"kind": "fee"},
    }])
    assert imported.status_code == 201
    statement_id = imported.json()["id"]
    suggestions = client.post(f"/finance/bank-statements/{statement_id}/suggest-matches")
    assert suggestions.status_code == 200
    assert suggestions.json()["suggestions_created"] == 0
    line = client.get(f"/finance/bank-statements/{statement_id}/lines").json()["items"][0]
    ignored = client.post(f"/finance/bank-statement-lines/{line['id']}/ignore", json={
        "reason": "银行手续费，非客户付款",
    })
    assert ignored.status_code == 200
    imports = client.get("/finance/bank-statements", params={"organization_id": organization_id})
    assert imports.status_code == 200
    assert imports.json()["items"][0]["status"] == "COMPLETED"


def test_statement_source_fields_and_match_decisions_are_immutable(client):
    organization_id = _create_company(client, "Immutable Statement Company")
    invoice_id, payment = _create_invoice(client, organization_id)
    imported, _ = _import_statement(client, organization_id, [_credit_line(reference=invoice_id)])
    statement_id = imported.json()["id"]
    line_id = client.get(f"/finance/bank-statements/{statement_id}/lines").json()["items"][0]["id"]
    confirmed = client.post(f"/finance/bank-statement-lines/{line_id}/confirm", json={
        "payment_id": payment["id"], "reason": "确认银行入账",
    })
    assert confirmed.status_code == 200

    generator, db = _tenant_session()
    try:
        with pytest.raises(DBAPIError):
            db.execute(text("UPDATE bank_statement_lines SET description = 'tampered' WHERE id = :id"), {"id": line_id})
            db.commit()
        db.rollback()
        with pytest.raises(DBAPIError):
            db.execute(text("UPDATE bank_statement_match_decisions SET reason = 'tampered' WHERE line_id = :id"), {"id": line_id})
            db.commit()
        db.rollback()
        with pytest.raises(DBAPIError):
            db.execute(text("UPDATE bank_statement_lines SET matched_payment_id = NULL, reconciliation_status = 'UNMATCHED', matched_by = NULL, matched_at = NULL WHERE id = :id"), {"id": line_id})
            db.commit()
        db.rollback()
    finally:
        generator.close()


def test_rejected_suggestion_remains_audited_and_is_not_reoffered(client):
    organization_id = _create_company(client, "Rejected Suggestion Company")
    invoice_id, payment = _create_invoice(client, organization_id)
    imported, _ = _import_statement(client, organization_id, [_credit_line(reference=invoice_id)])
    statement_id = imported.json()["id"]
    suggested = client.post(f"/finance/bank-statements/{statement_id}/suggest-matches")
    assert suggested.status_code == 200
    line = client.get(f"/finance/bank-statements/{statement_id}/lines").json()["items"][0]

    rejected = client.post(f"/finance/bank-statement-lines/{line['id']}/reject", json={
        "payment_id": payment["id"], "reason": "参考号虽相似但人工核验不一致",
    })
    assert rejected.status_code == 200
    assert rejected.json()["reconciliation_status"] == "UNMATCHED"

    suggestions = client.get(f"/finance/bank-statement-lines/{line['id']}/suggestions")
    assert suggestions.status_code == 200
    assert suggestions.json()[0]["latest_decision"] == "REJECTED"

    rerun = client.post(f"/finance/bank-statements/{statement_id}/suggest-matches")
    assert rerun.status_code == 200
    assert rerun.json()["suggestions_created"] == 0

    repeated = client.post(f"/finance/bank-statement-lines/{line['id']}/reject", json={
        "payment_id": payment["id"], "reason": "重复拒绝测试",
    })
    assert repeated.status_code == 409


def test_fully_reversed_payment_is_not_suggested_or_confirmed(client):
    organization_id = _create_company(client, "Reversed Payment Company")
    invoice_id, payment = _create_invoice(client, organization_id)
    reversal = client.post(f"/payments/{payment['id']}/reversals", json={
        "amount_usd": "25.00", "reason": "全额退款并冲正原收款",
    })
    assert reversal.status_code == 200, reversal.text

    imported, _ = _import_statement(client, organization_id, [_credit_line(reference=invoice_id)])
    statement_id = imported.json()["id"]
    suggestions = client.post(f"/finance/bank-statements/{statement_id}/suggest-matches")
    assert suggestions.status_code == 200
    assert suggestions.json()["suggestions_created"] == 0
    line = client.get(f"/finance/bank-statements/{statement_id}/lines").json()["items"][0]
    confirmed = client.post(f"/finance/bank-statement-lines/{line['id']}/confirm", json={
        "payment_id": payment["id"], "reason": "尝试匹配已全额冲正支付",
    })
    assert confirmed.status_code == 409


def test_bank_transfer_requires_reference_and_cash_cannot_be_reconciled(client):
    organization_id = _create_company(client, "Bank Method Company")
    generator, db = _tenant_session()
    invoice_id = uuid.uuid4().hex
    try:
        db.add(models.Invoice(
            id=invoice_id, invoice_type=models.InvoiceType.OTHER,
            organization_id=organization_id, period="2026-12",
            description="Bank method test", amount_usd=Decimal("10.00"),
            paid_amount_usd=Decimal("0.00"), status=models.InvoiceStatus.UNPAID,
            due_date=date.today(),
        ))
        db.commit()
    finally:
        generator.close()

    missing_reference = client.post("/payments", json={
        "invoice_id": invoice_id, "amount_usd": "10.00", "method": "bank_transfer",
    })
    assert missing_reference.status_code == 400
    cash = client.post("/payments", json={
        "invoice_id": invoice_id, "amount_usd": "10.00", "method": "cash",
    })
    assert cash.status_code == 200
    imported, _ = _import_statement(client, organization_id, [_credit_line(reference=invoice_id, amount="10.00")])
    statement_id = imported.json()["id"]
    suggestions = client.post(f"/finance/bank-statements/{statement_id}/suggest-matches")
    assert suggestions.status_code == 200
    assert suggestions.json()["suggestions_created"] == 0
    line = client.get(f"/finance/bank-statements/{statement_id}/lines").json()["items"][0]
    confirm = client.post(f"/finance/bank-statement-lines/{line['id']}/confirm", json={
        "payment_id": cash.json()["id"], "reason": "现金收款不能用于银行流水匹配",
    })
    assert confirm.status_code == 409


def test_reconciliation_write_policy_requires_finance_admin_role():
    staff = TenantContext(
        user_id="staff-user", tenant_id="tenant", tenant_slug="tenant",
        tenant_role="STAFF", is_platform_super_admin=False,
    )
    with pytest.raises(HTTPException) as denied:
        enforce_tenant_role(staff, "POST", "/finance/bank-statements/import")
    assert denied.value.status_code == 403

    viewer = TenantContext(
        user_id="viewer-user", tenant_id="tenant", tenant_slug="tenant",
        tenant_role="VIEWER", is_platform_super_admin=False,
    )
    with pytest.raises(HTTPException) as viewer_denied:
        enforce_tenant_role(viewer, "POST", "/finance/bank-statement-lines/line/confirm")
    assert viewer_denied.value.status_code == 403
    enforce_tenant_role(staff, "GET", "/finance/bank-statements")
