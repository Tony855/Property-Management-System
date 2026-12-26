from app import models
from app.main import app
from app.tenancy import get_tenant_db


def _invoice_and_payment(client, *, amount=100, paid=60):
    org = client.post("/organizations", json={"name": "财务冲正测试", "org_type": "property"}).json()
    building = client.post("/buildings", json={"organization_id": org["id"], "name": "A栋"}).json()
    room = client.post("/rooms", json={"building_id": building["id"], "code": "FIN-01"}).json()
    person = client.post("/persons", json={"name": "财务住户"}).json()
    contract = client.post("/contracts", json={
        "room_id": room["id"], "person_id": person["id"],
        "start_date": "2026-01-01", "monthly_rent": amount,
    }).json()
    invoice = client.post("/invoices/rent", json={
        "contract_id": contract["id"], "period": "2026-12",
    }).json()
    if amount != 100:
        # Keep test inputs deterministic; rent invoice is sourced from the contract.
        pass
    payment = client.post("/payments", json={
        "invoice_id": invoice["id"], "amount_usd": paid, "method": "cash",
    })
    assert payment.status_code == 200, payment.text
    return invoice["id"], payment.json()["id"]


def test_partial_payment_reversal_updates_invoice_and_keeps_source_payment(client):
    invoice_id, payment_id = _invoice_and_payment(client, paid=60)
    response = client.post(f"/payments/{payment_id}/reversals", json={
        "amount_usd": 20, "reason": "部分退款，租户多付调整",
    })
    assert response.status_code == 200, response.text
    assert response.json()["actor_id"] == "test-user"
    invoice = client.get(f"/invoices/{invoice_id}").json()
    assert invoice["paid_amount_usd"] == 40
    assert invoice["status"] == "partially_paid"
    reversals = client.get(f"/payments/{payment_id}/reversals")
    assert reversals.status_code == 200
    assert len(reversals.json()) == 1
    payments = client.get("/payments", params={"invoice_id": invoice_id}).json()
    assert len(payments) == 1
    assert payments[0]["amount_usd"] == 60


def test_payment_reversal_cannot_exceed_unreversed_payment(client):
    invoice_id, payment_id = _invoice_and_payment(client, paid=60)
    first = client.post(f"/payments/{payment_id}/reversals", json={
        "amount_usd": 40, "reason": "首次部分冲正",
    })
    assert first.status_code == 200
    second = client.post(f"/payments/{payment_id}/reversals", json={
        "amount_usd": 21, "reason": "超过剩余可冲正金额",
    })
    assert second.status_code == 400
    assert "尚未冲正" in second.json()["detail"]
    assert client.get(f"/invoices/{invoice_id}").json()["paid_amount_usd"] == 20


def test_invoice_credit_and_debit_adjustments_are_audited(client):
    invoice_id, _ = _invoice_and_payment(client, paid=60)
    credit = client.post(f"/invoices/{invoice_id}/adjustments", json={
        "adjustment_type": "CREDIT", "amount_usd": 10, "reason": "经批准的租金减免",
    })
    assert credit.status_code == 200, credit.text
    assert credit.json()["previous_amount_usd"] == 100
    assert credit.json()["new_amount_usd"] == 90
    debit = client.post(f"/invoices/{invoice_id}/adjustments", json={
        "adjustment_type": "DEBIT", "amount_usd": 5, "reason": "补录费用",
    })
    assert debit.status_code == 200, debit.text
    invoice = client.get(f"/invoices/{invoice_id}").json()
    assert invoice["amount_usd"] == 95
    assert invoice["paid_amount_usd"] == 60
    history = client.get(f"/invoices/{invoice_id}/adjustments")
    assert history.status_code == 200
    assert len(history.json()) == 2


def test_credit_adjustment_cannot_reduce_invoice_below_paid_amount(client):
    invoice_id, _ = _invoice_and_payment(client, paid=60)
    response = client.post(f"/invoices/{invoice_id}/adjustments", json={
        "adjustment_type": "CREDIT", "amount_usd": 41, "reason": "超额减免测试",
    })
    assert response.status_code == 400
    assert "不能低于已入账金额" in response.json()["detail"]
    assert client.get(f"/invoices/{invoice_id}").json()["amount_usd"] == 100


def test_broadband_finance_reversal_is_rejected_until_entitlement_ledger_exists(client):
    org = client.post("/organizations", json={"name": "宽带退款限制", "org_type": "property"}).json()
    building = client.post("/buildings", json={"organization_id": org["id"], "name": "B栋"}).json()
    room = client.post("/rooms", json={"building_id": building["id"], "code": "BB-FIN"}).json()
    plan = client.post("/broadband/plans", json={
        "name": "100M", "bandwidth_mbps": 100, "monthly_price": 20,
    }).json()
    sub = client.post("/broadband/subscriptions", json={
        "room_id": room["id"], "plan_id": plan["id"], "start_date": "2026-12-01",
    }).json()
    invoice = client.post(f"/broadband/subscriptions/{sub['id']}/renew", json={"months": 1}).json()
    payment = client.post("/payments", json={
        "invoice_id": invoice["id"], "amount_usd": 20, "method": "cash",
    }).json()
    response = client.post(f"/payments/{payment['id']}/reversals", json={
        "amount_usd": 20, "reason": "宽带退款限制测试",
    })
    assert response.status_code == 400
    assert "服务权益冲回" in response.json()["detail"]
