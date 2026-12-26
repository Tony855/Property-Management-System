from decimal import Decimal


def _utility_meter(client, *, meter_type="water", last_reading=10):
    org = client.post("/organizations", json={
        "name": "Utility reading integrity", "org_type": "property",
    }).json()
    building = client.post("/buildings", json={
        "organization_id": org["id"], "name": "Meter building",
    }).json()
    room = client.post("/rooms", json={
        "building_id": building["id"], "code": "M-101",
    }).json()
    meter = client.post("/utilities/meters", json={
        "room_id": room["id"], "meter_type": meter_type,
        "meter_no": "METER-101", "unit_price": 1.25,
        "last_reading": last_reading,
    })
    assert meter.status_code == 200, meter.text
    return meter.json()


def test_utility_readings_reject_duplicate_meter_date(client):
    meter = _utility_meter(client)
    payload = {
        "meter_id": meter["id"],
        "reading_date": "2026-12-20",
        "reading_value": 12,
    }
    first = client.post("/utilities/readings", json=payload)
    assert first.status_code == 200, first.text
    duplicate = client.post("/utilities/readings", json=payload)
    assert duplicate.status_code == 400
    assert "日期必须晚于" in duplicate.json()["detail"]


def test_utility_readings_require_strictly_increasing_dates(client):
    meter = _utility_meter(client)
    first = client.post("/utilities/readings", json={
        "meter_id": meter["id"], "reading_date": "2026-12-20",
        "reading_value": 12,
    })
    assert first.status_code == 200, first.text

    earlier = client.post("/utilities/readings", json={
        "meter_id": meter["id"], "reading_date": "2026-12-19",
        "reading_value": 13,
    })
    assert earlier.status_code == 400
    assert "日期必须晚于" in earlier.json()["detail"]
    readings = client.get(f"/utilities/readings?meter_id={meter['id']}")
    assert readings.status_code == 200
    assert len(readings.json()) == 1


def test_utility_readings_reject_decreasing_values_without_extra_invoice(client):
    meter = _utility_meter(client)
    first = client.post("/utilities/readings", json={
        "meter_id": meter["id"], "reading_date": "2026-12-20",
        "reading_value": 12,
    })
    assert first.status_code == 200, first.text

    decreased = client.post("/utilities/readings", json={
        "meter_id": meter["id"], "reading_date": "2026-12-21",
        "reading_value": 11,
    })
    assert decreased.status_code == 400
    assert "不能小于最近一次有效读数" in decreased.json()["detail"]
    readings = client.get(f"/utilities/readings?meter_id={meter['id']}")
    assert readings.status_code == 200
    assert len(readings.json()) == 1


def test_utility_reading_generates_exact_consumption_invoice(client):
    meter = _utility_meter(client, last_reading=100)
    response = client.post("/utilities/readings", json={
        "meter_id": meter["id"], "reading_date": "2026-12-20",
        "reading_value": 108,
    })
    assert response.status_code == 200, response.text
    body = response.json()
    assert Decimal(str(body["consumption"])) == Decimal("8.00")
    assert Decimal(str(body["amount"])) == Decimal("10.00")
    assert body["invoice_id"]
