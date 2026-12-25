from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.main import app
from app.tenancy import enforce_tenant_role


def context(role, super_admin=False):
    return SimpleNamespace(
        tenant_role=role,
        is_platform_super_admin=super_admin,
    )


@pytest.mark.parametrize("role", [
    "TENANT_OWNER", "TENANT_ADMIN", "PROPERTY_MANAGER", "STAFF", "VIEWER",
])
def test_all_active_roles_can_read_tenant_data(role):
    enforce_tenant_role(context(role), "GET", "/organizations")


@pytest.mark.parametrize("role", ["TENANT_OWNER", "TENANT_ADMIN", "PROPERTY_MANAGER", "STAFF"])
def test_operational_staff_roles_can_write_operational_data(role):
    enforce_tenant_role(context(role), "POST", "/rooms")


@pytest.mark.parametrize("role", ["STAFF", "VIEWER"])
def test_staff_and_viewer_cannot_write_financial_data(role):
    with pytest.raises(HTTPException) as error:
        enforce_tenant_role(context(role), "POST", "/payments")
    assert error.value.status_code == 403


def test_viewer_cannot_write_any_business_resource():
    with pytest.raises(HTTPException) as error:
        enforce_tenant_role(context("VIEWER"), "DELETE", "/persons/123")
    assert error.value.status_code == 403


def test_platform_super_admin_bypasses_tenant_role_matrix():
    enforce_tenant_role(context("PLATFORM_SUPER_ADMIN", True), "DELETE", "/payments/123")


def test_business_routes_reject_requests_without_bearer_token():
    with TestClient(app) as client:
        response = client.get("/organizations")
    assert response.status_code == 401


def test_all_business_routers_use_tenant_scoped_database_dependency():
    root = Path(__file__).resolve().parents[1] / "app" / "routers"
    router_files = [
        "organizations.py", "rooms.py", "persons.py", "contracts.py",
        "access.py", "utilities.py", "broadband.py", "payments.py",
    ]
    for filename in router_files:
        source = (root / filename).read_text(encoding="utf-8")
        assert "from app.tenancy import get_tenant_db as get_db" in source, filename
        assert "from app.database import get_db" not in source, filename
