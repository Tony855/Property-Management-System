from datetime import date


def test_rental_full_flow(client):
    # 1. 创建物业组织 + 楼栋 + 房间
    org = client.post("/organizations", json={
        "name": "阳光花园物业", "org_type": "property",
    }).json()

    building = client.post("/buildings", json={
        "organization_id": org["id"], "name": "1号楼", "code": "B1",
    }).json()

    room = client.post("/rooms", json={
        "building_id": building["id"], "code": "0101", "floor": 1,
        "area_sqm": 45.5, "monthly_rent": 500.00,
    }).json()
    assert room["status"] == "vacant"

    # 2. 创建租户并签合同
    tenant = client.post("/persons", json={
        "name": "张三", "phone": "13800000000", "person_type": "tenant",
    }).json()

    contract = client.post("/contracts", json={
        "room_id": room["id"], "person_id": tenant["id"],
        "start_date": "2026-01-01", "monthly_rent": 500.00, "deposit": 1000.00,
    }).json()
    assert contract["status"] == "active"

    room_after = client.get(f"/rooms/{room['id']}").json()
    assert room_after["status"] == "occupied"

    # 3. 生成租金账单(现金支付)
    rent_invoice = client.post("/invoices/rent", json={
        "contract_id": contract["id"], "period": "2026-06",
    }).json()
    assert rent_invoice["amount_usd"] == 500.00
    assert rent_invoice["status"] == "unpaid"

    pay = client.post("/payments", json={
        "invoice_id": rent_invoice["id"], "amount_usd": 500.00, "method": "cash",
        "received_by": "前台-李四",
    }).json()
    assert pay["method"] == "cash"

    invoice_after = client.get(f"/invoices/{rent_invoice['id']}").json()
    assert invoice_after["status"] == "paid"
    assert invoice_after["paid_amount_usd"] == 500.00

    # 4. 水电表 + 抄表生成账单(USDT 支付)
    water_meter = client.post("/utilities/meters", json={
        "room_id": room["id"], "meter_type": "water", "meter_no": "W-0101",
        "unit_price": 1.20, "last_reading": 100,
    }).json()

    reading = client.post("/utilities/readings", json={
        "meter_id": water_meter["id"], "reading_date": "2026-06-15", "reading_value": 115,
    }).json()
    assert reading["consumption"] == 15
    assert reading["amount"] == 18.00  # 15 * 1.20

    water_invoice_id = reading["invoice_id"]
    usdt_pay = client.post("/payments", json={
        "invoice_id": water_invoice_id, "amount_usd": 18.00, "method": "usdt",
        "usdt_tx_hash": "0xabc123deadbeef",
    }).json()
    assert usdt_pay["method"] == "usdt"
    assert usdt_pay["usdt_tx_hash"] == "0xabc123deadbeef"

    # 5. USDT 支付必须提供交易哈希
    elec_meter = client.post("/utilities/meters", json={
        "room_id": room["id"], "meter_type": "electricity", "unit_price": 0.18,
    }).json()
    elec_reading = client.post("/utilities/readings", json={
        "meter_id": elec_meter["id"], "reading_date": "2026-06-15", "reading_value": 50,
    }).json()
    bad_pay = client.post("/payments", json={
        "invoice_id": elec_reading["invoice_id"], "amount_usd": elec_reading["amount"],
        "method": "usdt",
    })
    assert bad_pay.status_code == 400

    # 6. 抄表读数不能小于上次读数
    bad_reading = client.post("/utilities/readings", json={
        "meter_id": water_meter["id"], "reading_date": "2026-07-01", "reading_value": 50,
    })
    assert bad_reading.status_code == 400

    # 7. 退租后房间应恢复空置
    client.post(f"/contracts/{contract['id']}/terminate")
    room_final = client.get(f"/rooms/{room['id']}").json()
    assert room_final["status"] == "vacant"


def test_overpayment_rejected(client):
    org = client.post("/organizations", json={"name": "测试物业", "org_type": "property"}).json()
    building = client.post("/buildings", json={"organization_id": org["id"], "name": "A栋"}).json()
    room = client.post("/rooms", json={"building_id": building["id"], "code": "001", "monthly_rent": 300}).json()
    tenant = client.post("/persons", json={"name": "王五"}).json()
    contract = client.post("/contracts", json={
        "room_id": room["id"], "person_id": tenant["id"], "start_date": "2026-01-01", "monthly_rent": 300,
    }).json()
    invoice = client.post("/invoices/rent", json={"contract_id": contract["id"], "period": "2026-06"}).json()

    resp = client.post("/payments", json={
        "invoice_id": invoice["id"], "amount_usd": 999.00, "method": "cash",
    })
    assert resp.status_code == 400


def test_partial_payment_then_full(client):
    org = client.post("/organizations", json={"name": "测试物业2", "org_type": "property"}).json()
    building = client.post("/buildings", json={"organization_id": org["id"], "name": "B栋"}).json()
    room = client.post("/rooms", json={"building_id": building["id"], "code": "002", "monthly_rent": 400}).json()
    tenant = client.post("/persons", json={"name": "赵六"}).json()
    contract = client.post("/contracts", json={
        "room_id": room["id"], "person_id": tenant["id"], "start_date": "2026-01-01", "monthly_rent": 400,
    }).json()
    invoice = client.post("/invoices/rent", json={"contract_id": contract["id"], "period": "2026-06"}).json()

    p1 = client.post("/payments", json={"invoice_id": invoice["id"], "amount_usd": 150, "method": "cash"}).json()
    inv_mid = client.get(f"/invoices/{invoice['id']}").json()
    assert inv_mid["status"] == "partially_paid"
    assert inv_mid["paid_amount_usd"] == 150.00

    p2 = client.post("/payments", json={
        "invoice_id": invoice["id"], "amount_usd": 250, "method": "usdt", "usdt_tx_hash": "0xfeed",
    }).json()
    inv_final = client.get(f"/invoices/{invoice['id']}").json()
    assert inv_final["status"] == "paid"
    assert inv_final["paid_amount_usd"] == 400.00
