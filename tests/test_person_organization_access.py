from fastapi import HTTPException
from types import SimpleNamespace

from app.tenancy import get_tenant_context


def test_person_routes_enforce_organization_scope(client):
    organization = client.post("/organizations", json={
        "name": "Scoped organization",
        "org_type": "company",
        "price_per_person": 1,
    })
    assert organization.status_code == 200
    organization_id = organization.json()["id"]

    created = client.post("/persons", json={
        "name": "Scoped employee",
        "organization_id": organization_id,
        "person_type": "employee",
    })
    assert created.status_code == 200
    person_id = created.json()["id"]

    from app.main import app
    app.dependency_overrides[get_tenant_context] = lambda: SimpleNamespace(
        user_id="limited-staff",
        tenant_id="test-tenant",
        tenant_slug="test",
        tenant_role="STAFF",
        is_platform_super_admin=False,
    )

    try:
        assert client.get("/persons").status_code == 200
        assert client.get("/persons").json() == []
        assert client.get(f"/persons/{person_id}").status_code == 404
        assert client.delete(f"/persons/{person_id}").status_code == 404

        denied_create = client.post("/persons", json={
            "name": "Unauthorized employee",
            "organization_id": organization_id,
            "person_type": "employee",
        })
        assert denied_create.status_code == 404

        denied_unassigned = client.post("/persons", json={
            "name": "Unassigned person",
            "person_type": "employee",
        })
        assert denied_unassigned.status_code == 403
    finally:
        app.dependency_overrides.pop(get_tenant_context, None)


def test_person_scope_helpers_fail_closed_for_unassigned_records():
    # Guardrail for non-admin contexts: unassigned records have no organization
    # grant to authorize against and therefore remain tenant-admin-only.
    from app.routers.persons import _require_admin_for_unassigned

    context = SimpleNamespace(
        is_platform_super_admin=False,
        tenant_role="VIEWER",
    )
    try:
        _require_admin_for_unassigned(context)
    except HTTPException as exc:
        assert exc.status_code == 403
    else:
        raise AssertionError("unassigned person access must be denied")
