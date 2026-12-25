from datetime import date, timedelta


def test_broadband_subscribe_and_renew(client):
    org = client.post("/organizations", json={"name": "宽带测试物业", "org_type": "property"}).json()
    building = client.post("/buildings", json={"organization_id": org["id"], "name": "D栋"}).json()
    room = client.post("/rooms", json={"building_id": building["id"], "code": "201"}).json()

    plan100 = client.post("/broadband/plans", json={
        "name": "100M 套餐", "bandwidth_mbps": 100, "monthly_price": 15.00,
    }).json()

    sub = client.post("/broadband/subscriptions", json={
        "room_id": room["id"], "plan_id": plan100["id"], "start_date": str(date.today()),
    }).json()
    assert sub["is_active"] is False  # 未支付前未激活

    status_before = client.get(f"/broadband/subscriptions/{sub['id']}/status").json()
    assert status_before["is_active"] is False

    invoice = client.post(f"/broadband/subscriptions/{sub['id']}/renew", json={
        "months": 2,
    }).json()
    assert invoice["amount_usd"] == 30.00  # 15 * 2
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


def test_broadband_upgrade_plan_pricing(client):
    org = client.post("/organizations", json={"name": "宽带测试物业2", "org_type": "property"}).json()
    building = client.post("/buildings", json={"organization_id": org["id"], "name": "E栋"}).json()
    room = client.post("/rooms", json={"building_id": building["id"], "code": "301"}).json()

    plan500 = client.post("/broadband/plans", json={
        "name": "500M 套餐", "bandwidth_mbps": 500, "monthly_price": 35.00,
    }).json()

    sub = client.post("/broadband/subscriptions", json={
        "room_id": room["id"], "plan_id": plan500["id"], "start_date": str(date.today()),
    }).json()

    invoice = client.post(f"/broadband/subscriptions/{sub['id']}/renew", json={
        "months": 1,
    }).json()
    assert invoice["amount_usd"] == 35.00
    assert invoice["status"] == "unpaid"
