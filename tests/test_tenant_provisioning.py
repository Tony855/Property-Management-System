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


def test_postgresql_tenant_provisioning_round_trip(monkeypatch):
    import os

    import psycopg2
    from psycopg2 import sql

    import pytest

    admin_url = os.getenv("PG_PROVISIONER_URL")
    if not admin_url:
        pytest.skip("PG_PROVISIONER_URL is not configured")
    tenant_id = str(uuid.uuid4())
    database_name, database_role = allocate_tenant_identifiers(tenant_id)
    tenant_url = None
    try:
        from app.tenant_provisioning import ensure_tenant_database

        tenant_url = ensure_tenant_database(
            tenant_id,
            database_name,
            database_role,
            admin_url,
            os.environ["EPMS_TENANT_SECRET_KEY"],
        )
        retry_url = ensure_tenant_database(
            tenant_id,
            database_name,
            database_role,
            admin_url,
            os.environ["EPMS_TENANT_SECRET_KEY"],
        )
        assert make_url(retry_url).password == make_url(tenant_url).password
        tenant_dsn = make_url(tenant_url).set(drivername="postgresql").render_as_string(hide_password=False)
        tenant_connection = psycopg2.connect(tenant_dsn)
        try:
            with tenant_connection.cursor() as cursor:
                cursor.execute("SELECT current_user, current_database(), current_setting('server_version_num')")
                current_user, current_database, version = cursor.fetchone()
                assert current_user == database_role
                assert current_database == database_name
                assert int(version) >= 180000
        finally:
            tenant_connection.close()

        # A tenant application role must be able to apply the actual schema migrations.
        from alembic import command
        from alembic.config import Config
        from app import database as app_database

        monkeypatch.setattr(app_database, "DATABASE_URL", tenant_url)
        command.upgrade(Config("alembic.ini"), "head")
        migrated_connection = psycopg2.connect(tenant_dsn)
        try:
            with migrated_connection.cursor() as cursor:
                cursor.execute("SELECT version_num FROM alembic_version")
                assert cursor.fetchone()[0]
        finally:
            migrated_connection.close()

        # The platform application role has no grant to this tenant database.
        denied_url = make_url(os.environ["PLATFORM_DATABASE_URL"]).set(
            drivername="postgresql", database=database_name
        ).render_as_string(hide_password=False)
        with pytest.raises(psycopg2.OperationalError):
            psycopg2.connect(denied_url)
    finally:
        admin_connection = psycopg2.connect(admin_url)
        admin_connection.autocommit = True
        try:
            with admin_connection.cursor() as cursor:
                cursor.execute(sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(database_name)))
                cursor.execute(sql.SQL("DROP ROLE IF EXISTS {}").format(sql.Identifier(database_role)))
        finally:
            admin_connection.close()
