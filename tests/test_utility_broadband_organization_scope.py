from types import SimpleNamespace

from app.tenancy import get_tenant_context


def _limited_staff():
    return SimpleNamespace(
        user_id="limited-operations-user",
        tenant_id="test-tenant",
        tenant_slug="test",
        tenant_role="STAFF",
        is_platform_super_admin=False,
    )


def test_organization_creation_is_admin_only(client):
    from app.main import app
    app.dependency_overrides[get_tenant_context] = lambda: _limited_staff()
    try:
        response = client.post("/organizations", json={
            "name": "Forbidden org",
            "org_type": "property",
        })
        assert response.status_code == 403
    finally:
        app.dependency_overrides.pop(get_tenant_context, None)


def test_utility_and_broadband_routes_enforce_room_organization_scope(client):
    organization = client.post("/organizations", json={
        "name": "Operations scope",
        "org_type": "property",
    }).json()
    building = client.post("/buildings", json={
        "organization_id": organization["id"],
        "name": "Operations building",
    }).json()
    room = client.post("/rooms", json={
        "building_id": building["id"],
        "code": "OP-101",
        "monthly_rent": 250,
    }).json()
    meter = client.post("/utilities/meters", json={
        "room_id": room["id"],
        "meter_type": "water",
        "meter_no": "W-OP-101",
        "unit_price": 1.25,
        "last_reading": 10,
    }).json()
    plan = client.post("/broadband/plans", json={
        "name": "100 Mbps",
        "bandwidth_mbps": 100,
        "monthly_price": 15,
    }).json()
    subscription = client.post("/broadband/subscriptions", json={
        "room_id": room["id"],
        "plan_id": plan["id"],
        "start_date": "2026-12-01",
    }).json()

    from app.main import app
    app.dependency_overrides[get_tenant_context] = lambda: _limited_staff()
    try:
        assert client.get("/utilities/meters").json() == []
        assert client.get(f"/utilities/meters?room_id={room['id']}").status_code == 404
        assert client.post("/utilities/readings", json={
            "meter_id": meter["id"],
            "reading_date": "2026-12-25",
            "reading_value": 11,
        }).status_code == 404
        assert client.get("/utilities/readings").json() == []
        assert client.get(f"/utilities/readings?meter_id={meter['id']}").status_code == 404

        assert client.get("/broadband/subscriptions").json() == []
        assert client.get(f"/broadband/subscriptions?room_id={room['id']}").status_code == 404
        assert client.get(f"/broadband/subscriptions/{subscription['id']}/status").status_code == 404
        assert client.post(f"/broadband/subscriptions/{subscription['id']}/renew", json={
            "months": 1,
        }).status_code == 404
        assert client.post("/broadband/subscriptions", json={
            "room_id": room["id"],
            "plan_id": plan["id"],
            "start_date": "2026-12-25",
        }).status_code == 404
        assert client.post("/broadband/plans", json={
            "name": "Staff plan",
            "bandwidth_mbps": 50,
            "monthly_price": 10,
        }).status_code == 403
    finally:
        app.dependency_overrides.pop(get_tenant_context, None)


def test_room_filter_cannot_probe_inaccessible_building(client):
    organization = client.post("/organizations", json={
        "name": "Private building scope",
        "org_type": "property",
    }).json()
    building = client.post("/buildings", json={
        "organization_id": organization["id"],
        "name": "Private building",
    }).json()

    from app.main import app
    app.dependency_overrides[get_tenant_context] = lambda: _limited_staff()
    try:
        response = client.get(f"/rooms?building_id={building['id']}")
        assert response.status_code == 404
    finally:
        app.dependency_overrides.pop(get_tenant_context, None)
