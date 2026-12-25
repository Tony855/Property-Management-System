def test_duplicate_usdt_transaction_hash_rejected(client):
    org = client.post("/organizations", json={"name": "链上交易测试", "org_type": "property"}).json()
    building = client.post("/buildings", json={"organization_id": org["id"], "name": "A栋"}).json()
    room = client.post("/rooms", json={"building_id": building["id"], "code": "USDT-01", "monthly_rent": 100}).json()
    person = client.post("/persons", json={"name": "测试住户"}).json()
    contract = client.post("/contracts", json={
        "room_id": room["id"], "person_id": person["id"],
        "start_date": "2026-01-01", "monthly_rent": 100,
    }).json()
    invoice = client.post("/invoices/rent", json={"contract_id": contract["id"], "period": "2026-08"}).json()
    first = client.post("/payments", json={
        "invoice_id": invoice["id"], "amount_usd": 25,
        "method": "usdt", "usdt_tx_hash": "0xduplicate-chain-hash",
    })
    assert first.status_code == 200
    second = client.post("/payments", json={
        "invoice_id": invoice["id"], "amount_usd": 25,
        "method": "usdt", "usdt_tx_hash": "0xduplicate-chain-hash",
    })
    assert second.status_code == 400
    assert "已登记" in second.json()["detail"]
    assert client.get(f"/invoices/{invoice['id']}").json()["paid_amount_usd"] == 25


def test_headcount_billing_period_cannot_be_duplicated(client):
    org = client.post("/organizations", json={"name": "重复计费测试", "org_type": "company", "price_per_person": 10}).json()
    payload = {"organization_id": org["id"], "period": "2026-08"}
    assert client.post("/headcount-billing", json=payload).status_code == 200
    duplicate = client.post("/headcount-billing", json=payload)
    assert duplicate.status_code == 400
    assert "已生成" in duplicate.json()["detail"]
