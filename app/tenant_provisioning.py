"""Safe, retryable PostgreSQL database-per-tenant provisioning primitives.

The provisioning URL must belong to a dedicated CREATEROLE/CREATEDB account,
not the platform application account. Tenant passwords are derived from a
root-managed 256-bit key and are never stored in the platform registry.
"""
import hashlib
import hmac
import os
import re
import uuid

import psycopg2
from psycopg2 import sql
from sqlalchemy.engine import make_url

SLUG_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{1,61}[a-z0-9])?$")


def validate_slug(slug: str) -> str:
    value = (slug or "").strip().lower()
    if not SLUG_RE.fullmatch(value):
        raise ValueError("Tenant slug must be 3-63 lowercase letters, digits or hyphens")
    return value


def derive_tenant_password(tenant_id: str, master_key_hex: str | None = None) -> str:
    raw = os.getenv("EPMS_TENANT_SECRET_KEY", "") if master_key_hex is None else master_key_hex
    try:
        key = bytes.fromhex(raw)
    except ValueError as exc:
        raise RuntimeError("EPMS_TENANT_SECRET_KEY must be a 64-character hex secret") from exc
    if len(key) < 32:
        raise RuntimeError("EPMS_TENANT_SECRET_KEY must contain at least 256 bits")
    return hmac.new(key, tenant_id.encode("ascii"), hashlib.sha256).hexdigest()


def allocate_tenant_identifiers(tenant_id: str) -> tuple[str, str]:
    suffix = uuid.UUID(tenant_id).hex[:20]
    return f"epms_t_{suffix}", f"epms_r_{suffix}"


def build_tenant_database_url(provisioner_url: str, database_name: str, database_role: str,
                              tenant_password: str) -> str:
    admin = make_url(provisioner_url)
    return admin.set(
        username=database_role,
        password=tenant_password,
        database=database_name,
        drivername="postgresql+psycopg2",
    ).render_as_string(hide_password=False)


def ensure_tenant_database(tenant_id: str, database_name: str, database_role: str,
                           provisioner_url: str, master_key_hex: str | None = None) -> str:
    """Create/reconcile the tenant login and database. Safe to retry after partial failure."""
    password = derive_tenant_password(tenant_id, master_key_hex)
    connection = psycopg2.connect(provisioner_url)
    connection.autocommit = True
    try:
        with connection.cursor() as cursor:
            cursor.execute("SHOW server_version_num")
            version = int(cursor.fetchone()[0])
            if version < 180000:
                raise RuntimeError(f"PostgreSQL 18+ required; server_version_num={version}")

            cursor.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (database_role,))
            role_exists = cursor.fetchone() is not None
            if role_exists:
                cursor.execute(
                    sql.SQL("ALTER ROLE {} WITH LOGIN PASSWORD {}").format(
                        sql.Identifier(database_role), sql.Literal(password)
                    )
                )
            else:
                cursor.execute(
                    sql.SQL("CREATE ROLE {} WITH LOGIN PASSWORD {}").format(
                        sql.Identifier(database_role), sql.Literal(password)
                    )
                )

            cursor.execute("SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname = %s",
                           (database_name,))
            existing_owner = cursor.fetchone()
            provisioner_role = connection.get_dsn_parameters()["user"]
            if existing_owner is None:
                cursor.execute(
                    sql.SQL("CREATE DATABASE {} OWNER {} ENCODING 'UTF8' TEMPLATE template0").format(
                        sql.Identifier(database_name), sql.Identifier(provisioner_role)
                    )
                )
            elif existing_owner[0] != provisioner_role:
                raise RuntimeError("Tenant database exists but is not owned by the provisioning role")

            cursor.execute(
                sql.SQL("REVOKE CONNECT, TEMPORARY ON DATABASE {} FROM PUBLIC").format(
                    sql.Identifier(database_name)
                )
            )
            cursor.execute(
                sql.SQL("GRANT CONNECT, CREATE, TEMPORARY ON DATABASE {} TO {}").format(
                    sql.Identifier(database_name), sql.Identifier(database_role)
                )
            )

        # The provisioning role owns the database. Grant only the schema
        # privileges the tenant application needs to run its own migrations.
        provisioner_dsn = make_url(provisioner_url).set(
            database=database_name, drivername="postgresql"
        ).render_as_string(hide_password=False)
        tenant_admin_connection = psycopg2.connect(provisioner_dsn)
        tenant_admin_connection.autocommit = True
        try:
            with tenant_admin_connection.cursor() as tenant_admin_cursor:
                tenant_admin_cursor.execute(
                    sql.SQL("GRANT USAGE, CREATE ON SCHEMA public TO {}").format(
                        sql.Identifier(database_role)
                    )
                )
        finally:
            tenant_admin_connection.close()

        tenant_url = build_tenant_database_url(provisioner_url, database_name, database_role, password)
        return tenant_url
    finally:
        connection.close()


def mark_tenant_state(session, tenant, status: str, error: str | None = None) -> None:
    allowed = {"PROVISIONING", "PENDING_MIGRATION", "ACTIVE", "FAILED", "SUSPENDED"}
    if status not in allowed:
        raise ValueError("Unsupported tenant lifecycle state")
    tenant.status = status
    tenant.last_error = (error or "")[:500] or None
    session.add(tenant)
    session.commit()
