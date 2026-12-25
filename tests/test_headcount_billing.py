def test_company_headcount_billing(client):
    company = client.post("/organizations", json={
        "name": "ABC科技公司", "org_type": "company", "price_per_person": 25.00,
    }).json()

    names = [f"员工{i}" for i in range(12)]
    for n in names:
        client.post("/persons", json={
            "name": n, "person_type": "employee", "organization_id": company["id"],
        })

    headcount = client.get(f"/organizations/{company['id']}/headcount").json()
    assert headcount["headcount"] == 12
    assert headcount["estimated_monthly_usd"] == 300.00

    record = client.post("/headcount-billing", json={
        "organization_id": company["id"], "period": "2026-06",
    }).json()
    assert record["headcount"] == 12
    assert record["amount_usd"] == 300.00

    invoice = client.get(f"/invoices/{record['invoice_id']}").json()
    assert invoice["invoice_type"] == "headcount"
    assert invoice["amount_usd"] == 300.00


def test_dormitory_headcount_billing_excludes_inactive(client):
    dorm = client.post("/organizations", json={
        "name": "1号宿舍楼", "org_type": "dormitory", "price_per_person": 10.00,
    }).json()

    persons = []
    for i in range(5):
        p = client.post("/persons", json={
            "name": f"住户{i}", "person_type": "dorm_resident", "organization_id": dorm["id"],
        }).json()
        persons.append(p)

    # 一人退宿
    client.delete(f"/persons/{persons[0]['id']}")

    record = client.post("/headcount-billing", json={
        "organization_id": dorm["id"], "period": "2026-06",
    }).json()
    assert record["headcount"] == 4
    assert record["amount_usd"] == 40.00


def test_headcount_billing_rejects_non_company_dorm(client):
    rental = client.post("/organizations", json={"name": "普通出租房", "org_type": "rental"}).json()
    resp = client.post("/headcount-billing", json={
        "organization_id": rental["id"], "period": "2026-06",
    })
    assert resp.status_code == 400
