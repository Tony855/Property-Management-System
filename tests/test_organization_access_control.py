from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.access_control import can_access_organization, require_organization_access


class FakeQuery:
    def __init__(self, result):
        self.result = result
    def filter(self, *args, **kwargs):
        return self
    def one_or_none(self):
        return self.result


class FakeDB:
    def __init__(self, result=None):
        self.result = result
    def query(self, model):
        return FakeQuery(self.result)


def ctx(user="staff-1", role="STAFF", super_admin=False):
    return SimpleNamespace(user_id=user, tenant_role=role, is_platform_super_admin=super_admin)


@pytest.mark.parametrize("role", ["TENANT_OWNER", "TENANT_ADMIN"])
def test_tenant_admin_roles_have_tenant_wide_organization_access(role):
    assert can_access_organization(FakeDB(), ctx(role=role), "org-1")
    assert can_access_organization(FakeDB(), ctx(role=role), "org-1", write=True)


def test_grant_is_required_for_non_admin():
    context = ctx()
    assert not can_access_organization(FakeDB(), context, "org-1")
    read_grant = SimpleNamespace(can_read=True, can_write=False)
    assert can_access_organization(FakeDB(read_grant), context, "org-1")
    assert not can_access_organization(FakeDB(read_grant), context, "org-1", write=True)
    write_grant = SimpleNamespace(can_read=True, can_write=True)
    assert can_access_organization(FakeDB(write_grant), context, "org-1", write=True)


def test_inaccessible_organization_is_hidden():
    with pytest.raises(HTTPException) as error:
        require_organization_access(FakeDB(), ctx(role="VIEWER"), "secret-org")
    assert error.value.status_code == 404


def test_platform_super_admin_has_access():
    assert can_access_organization(FakeDB(), ctx(role="PLATFORM_SUPER_ADMIN", super_admin=True), "org-1", write=True)
