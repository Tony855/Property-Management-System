from types import SimpleNamespace

from app.tenancy import get_tenant_context


def test_contract_and_finance_routes_enforce_organization_grants(client):
    organization = client.post("/organizations", json={
        "name": "Finance scope",
        "org_type": "property",
    }).json()
    building = client.post("/buildings", json={
        "organization_id": organization["id"],
        "name": "Scope building",
    }).json()
    room = client.post("/rooms", json={
        "building_id": building["id"],
        "code": "S-101",
        "monthly_rent": 300,
    }).json()
    person = client.post("/persons", json={"name": "Scope tenant"}).json()
    contract = client.post("/contracts", json={
        "room_id": room["id"],
        "person_id": person["id"],
        "start_date": "2026-01-01",
        "monthly_rent": 300,
    }).json()
    invoice = client.post("/invoices/rent", json={
        "contract_id": contract["id"],
        "period": "2026-12",
    }).json()

    from app.main import app
    app.dependency_overrides[get_tenant_context] = lambda: SimpleNamespace(
        user_id="limited-finance-user",
        tenant_id="test-tenant",
        tenant_slug="test",
        tenant_role="STAFF",
        is_platform_super_admin=False,
    )
    try:
        assert client.get("/contracts").json() == []
        assert client.get(f"/contracts?room_id={room['id']}").status_code == 404
        assert client.post(f"/contracts/{contract['id']}/terminate").status_code == 404
        assert client.get("/invoices").json() == []
        assert client.get(f"/invoices/{invoice['id']}").status_code == 404
        assert client.post("/payments", json={
            "invoice_id": invoice["id"],
            "amount_usd": 10,
            "method": "cash",
        }).status_code == 404
        assert client.get("/payments").json() == []
        assert client.get(f"/payments?invoice_id={invoice['id']}").status_code == 404
    finally:
        app.dependency_overrides.pop(get_tenant_context, None)


def test_invoice_scope_helpers_fail_closed_for_orphan_invoice():
    from fastapi import HTTPException
    from app.resource_scope import require_invoice_access
    from app.models import Invoice

    context = SimpleNamespace(
        is_platform_super_admin=False,
        tenant_role="VIEWER",
    )
    orphan = Invoice(
        id="orphan",
        invoice_type="other",
        amount_usd=1,
        paid_amount_usd=0,
    )
    try:
        require_invoice_access(None, context, orphan)
    except HTTPException as exc:
        assert exc.status_code == 404
    else:
        raise AssertionError("orphan invoice must be admin-only")
