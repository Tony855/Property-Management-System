import uuid

import pytest
from sqlalchemy.engine import make_url

from app.tenant_provisioning import (
    allocate_tenant_identifiers,
    build_tenant_database_url,
    derive_tenant_password,
    validate_slug,
)


def test_tenant_slug_is_normalized():
    assert validate_slug("  Acme-Cambodia  ") == "acme-cambodia"


@pytest.mark.parametrize("slug", ["", "ab", "-acme", "acme-", "a_b", "a b", "a" * 64])
def test_invalid_tenant_slug_is_rejected(slug):
    with pytest.raises(ValueError):
        validate_slug(slug)


def test_tenant_identifiers_are_safe_and_deterministic():
    tenant_id = str(uuid.uuid4())
    database_name, database_role = allocate_tenant_identifiers(tenant_id)
    assert database_name.startswith("epms_t_")
    assert database_role.startswith("epms_r_")
    assert len(database_name) <= 63
    assert len(database_role) <= 63
    assert allocate_tenant_identifiers(tenant_id) == (database_name, database_role)


def test_tenant_password_is_keyed_and_deterministic():
    tenant_id = str(uuid.uuid4())
    key = "ab" * 32
    first = derive_tenant_password(tenant_id, key)
    assert first == derive_tenant_password(tenant_id, key)
    assert first != derive_tenant_password(tenant_id, "cd" * 32)
    assert len(first) == 64


@pytest.mark.parametrize("key", ["", "abc", "zz" * 32])
def test_invalid_tenant_master_key_is_rejected(key):
    with pytest.raises(RuntimeError):
        derive_tenant_password(str(uuid.uuid4()), key)


def test_tenant_url_uses_generated_tenant_credentials():
    url = build_tenant_database_url(
        "postgresql://provisioner:secret@db:5432/postgres",
        "epms_t_0123456789abcdef",
        "epms_r_0123456789abcdef",
        "derived_password",
    )
    parsed = make_url(url)
    assert parsed.drivername == "postgresql+psycopg2"
    assert parsed.username == "epms_r_0123456789abcdef"
    assert parsed.password == "derived_password"
    assert parsed.database == "epms_t_0123456789abcdef"
