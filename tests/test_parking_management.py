from datetime import datetime, timedelta, timezone


def _setup_parking(client, hourly_rate="2.50"):
    organization = client.post("/organizations", json={
        "name": "Parking Property", "org_type": "property",
    }).json()
    person = client.post("/persons", json={
        "name": "Vehicle Owner", "organization_id": organization["id"],
    }).json()
    space = client.post("/parking/spaces", json={
        "organization_id": organization["id"],
        "space_code": "P-001",
        "location": "B1",
        "hourly_rate_usd": hourly_rate,
    })
    assert space.status_code == 201, space.text
    vehicle = client.post("/parking/vehicles", json={
        "organization_id": organization["id"],
        "person_id": person["id"],
        "plate_number": "KH-1234",
        "vehicle_type": "CAR",
        "make_model": "Toyota Camry",
        "color": "White",
    })
    assert vehicle.status_code == 201, vehicle.text
    return organization, person, space.json(), vehicle.json()


def _create_permit(client, organization, vehicle, space=None):
    now = datetime.now(timezone.utc)
    response = client.post("/parking/permits", json={
        "vehicle_id": vehicle["id"],
        "space_id": space["id"] if space else None,
        "valid_from": (now - timedelta(hours=1)).isoformat(),
        "valid_to": (now + timedelta(hours=4)).isoformat(),
    })
    return response


def test_parking_entry_exit_calculates_fee_and_creates_invoice(client):
    organization, person, space, vehicle = _setup_parking(client)
    permit = _create_permit(client, organization, vehicle, space)
    assert permit.status_code == 201, permit.text

    entered = client.post("/parking/entry", json={
        "vehicle_id": vehicle["id"], "space_id": space["id"],
    })
    assert entered.status_code == 201, entered.text
    session = entered.json()
    assert session["status"] == "IN_PARKING"
    assert session["hourly_rate_snapshot_usd"] == 2.5

    occupied = client.get(f"/parking/spaces?organization_id={organization['id']}").json()
    assert occupied[0]["status"] == "OCCUPIED"
    duplicate_entry = client.post("/parking/entry", json={
        "vehicle_id": vehicle["id"], "space_id": space["id"],
    })
    assert duplicate_entry.status_code == 409

    exited = client.post(f"/parking/sessions/{session['id']}/exit", json={"note": "Vehicle departed"})
    assert exited.status_code == 200, exited.text
    completed = exited.json()
    assert completed["status"] == "COMPLETED"
    assert completed["billable_hours"] == 1
    assert completed["fee_amount_usd"] == 2.5
    assert completed["invoice_id"]

    available = client.get(f"/parking/spaces?organization_id={organization['id']}").json()
    assert available[0]["status"] == "AVAILABLE"
    invoices = client.get(f"/invoices?organization_id={organization['id']}").json()
    parking_invoice = next(row for row in invoices if row["id"] == completed["invoice_id"])
    assert parking_invoice["amount_usd"] == 2.5
    assert parking_invoice["status"] == "unpaid"

    events = client.get(f"/parking/sessions/{session['id']}/events")
    assert events.status_code == 200
    assert [row["event_type"] for row in events.json()] == ["ENTRY", "EXIT"]
    assert client.post(f"/parking/sessions/{session['id']}/exit", json={}).status_code == 409


def test_parking_entry_requires_active_permit_and_valid_space(client):
    organization, person, space, vehicle = _setup_parking(client)
    no_permit = client.post("/parking/entry", json={
        "vehicle_id": vehicle["id"], "space_id": space["id"],
    })
    assert no_permit.status_code == 409

    permit = _create_permit(client, organization, vehicle, space)
    assert permit.status_code == 201
    revoked = client.post(f"/parking/permits/{permit.json()['id']}/revoke", json={"note": "Permit withdrawn"})
    assert revoked.status_code == 200
    denied = client.post("/parking/entry", json={
        "vehicle_id": vehicle["id"], "space_id": space["id"],
    })
    assert denied.status_code == 409


def test_parking_permit_and_vehicle_are_organization_scoped(client):
    organization, person, space, vehicle = _setup_parking(client)
    other = client.post("/organizations", json={
        "name": "Other Parking Org", "org_type": "property",
    }).json()
    cross_org_vehicle = client.post("/parking/vehicles", json={
        "organization_id": other["id"], "person_id": person["id"],
        "plate_number": "KH-9999", "vehicle_type": "CAR",
    })
    assert cross_org_vehicle.status_code == 422

    permit = _create_permit(client, organization, vehicle, space)
    assert permit.status_code == 201
    duplicate_permit = _create_permit(client, organization, vehicle, space)
    assert duplicate_permit.status_code == 409


def test_parking_permit_cannot_be_revoked_while_vehicle_is_inside(client):
    organization, person, space, vehicle = _setup_parking(client, hourly_rate="0")
    permit = _create_permit(client, organization, vehicle, space)
    assert permit.status_code == 201
    entered = client.post("/parking/entry", json={
        "vehicle_id": vehicle["id"], "space_id": space["id"],
    })
    assert entered.status_code == 201
    revoked = client.post(f"/parking/permits/{permit.json()['id']}/revoke", json={})
    assert revoked.status_code == 409
