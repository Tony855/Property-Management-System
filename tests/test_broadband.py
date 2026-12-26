from datetime import date\n\nfrom dateutil.relativedelta import relativedelta


def _broadband_fixture(client, *, start_date=None):
    org = client.post("/organizations", json={
        "name": "宽带生命周期测试物业", "org_type": "property",
    }).json()
    building = client.post("/buildings", json={
        "organization_id": org["id"], "name": "Lifecycle building",
    }).json()
    room = client.post("/rooms", json={
        "building_id": building["id"], "code": "BB-101",
    }).json()
    plan = client.post("/broadband/plans", json={
        "name": "100M 生命周期套餐", "bandwidth_mbps": 100, "monthly_price": 15,
    }).json()
    sub = client.post("/broadband/subscriptions", json={
        "room_id": room["id"], "plan_id": plan["id"],
        "start_date": str(start_date or date.today()),
    }).json()
    return sub, plan


def test_broadband_subscribe_and_renew(client):
    sub, _ = _broadband_fixture(client)
    assert sub["is_active"] is False

    status_before = client.get(f"/broadband/subscriptions/{sub['id']}/status").json()
    assert status_before["is_active"] is False

    invoice = client.post(f"/broadband/subscriptions/{sub['id']}/renew", json={
        "months": 2,
    }).json()
    assert invoice["amount_usd"] == 30.00
    assert invoice["status"] == "unpaid"

    status_pending = client.get(f"/broadband/subscriptions/{sub['id']}/status").json()
    assert status_pending["is_active"] is False

    payment = client.post("/payments", json={
        "invoice_id": invoice["id"], "amount_usd": 30.00,
        "method": "usdt", "usdt_tx_hash": "0xbroadband001",
    })
    assert payment.status_code == 200

    status_after = client.get(f"/broadband/subscriptions/{sub['id']}/status").json()
    assert status_after["is_active"] is True
    assert status_after["expired"] is False


def test_broadband_renewal_returns_same_pending_invoice(client):
    sub, _ = _broadband_fixture(client)
    url = f"/broadband/subscriptions/{sub['id']}/renew"
    first = client.post(url, json={"months": 2})
    repeated = client.post(url, json={"months": 2})
    assert first.status_code == 200, first.text
    assert repeated.status_code == 200, repeated.text
    assert repeated.json()["id"] == first.json()["id"]
    assert client.get("/invoices").status_code == 200


def test_broadband_cannot_create_conflicting_pending_renewal(client):
    sub, _ = _broadband_fixture(client)
    url = f"/broadband/subscriptions/{sub['id']}/renew"
    first = client.post(url, json={"months": 1})
    assert first.status_code == 200, first.text
    conflict = client.post(url, json={"months": 3})
    assert conflict.status_code == 400
    assert "已有待支付续费账单" in conflict.json()["detail"]


def test_broadband_partial_payment_does_not_extend_service(client):
    sub, _ = _broadband_fixture(client)
    url = f"/broadband/subscriptions/{sub['id']}/renew"
    invoice = client.post(url, json={"months": 2}).json()
    before = client.get(f"/broadband/subscriptions/{sub['id']}/status").json()

    partial = client.post("/payments", json={
        "invoice_id": invoice["id"], "amount_usd": 10,
        "method": "cash",
    })
    assert partial.status_code == 200, partial.text
    still_pending = client.post(url, json={"months": 2})
    assert still_pending.status_code == 200
    assert still_pending.json()["id"] == invoice["id"]
    after_partial = client.get(f"/broadband/subscriptions/{sub['id']}/status").json()
    assert after_partial["paid_until"] == before["paid_until"]
    assert after_partial["is_active"] is False

    final = client.post("/payments", json={
        "invoice_id": invoice["id"], "amount_usd": 20,
        "method": "cash",
    })
    assert final.status_code == 200, final.text
    after_full = client.get(f"/broadband/subscriptions/{sub['id']}/status").json()
    assert after_full["is_active"] is True
    assert after_full["paid_until"] == str(date.today() + relativedelta(months=2))

    replay = client.post("/payments", json={
        "invoice_id": invoice["id"], "amount_usd": 1,
        "method": "cash",
    })
    assert replay.status_code == 400


def test_broadband_upgrade_plan_pricing(client):
    sub, plan = _broadband_fixture(client)
    invoice = client.post(f"/broadband/subscriptions/{sub['id']}/renew", json={
        "months": 1,
    }).json()
    assert invoice["amount_usd"] == 15.00
    assert invoice["status"] == "unpaid"
