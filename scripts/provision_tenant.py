#!/usr/bin/env python3
"""Provision one tenant database and apply the tenant schema.

Run only from the trusted operations environment. Never expose this command as
an unauthenticated HTTP endpoint.
"""
import argparse
import os
import subprocess
import sys
import uuid
from pathlib import Path

from sqlalchemy import select

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.platform_database import create_platform_session_factory  # noqa: E402
from app.platform_models import PlatformTenant  # noqa: E402
from app.tenant_provisioning import (  # noqa: E402
    allocate_tenant_identifiers,
    ensure_tenant_database,
    mark_tenant_state,
    validate_slug,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Create or resume an EPMS tenant database")
    parser.add_argument("--slug", required=True)
    parser.add_argument("--display-name", required=True)
    args = parser.parse_args()

    slug = validate_slug(args.slug)
    display_name = args.display_name.strip()
    if not display_name or len(display_name) > 200:
        parser.error("--display-name must contain 1-200 characters")

    provisioner_url = os.getenv("PG_PROVISIONER_URL")
    if not provisioner_url:
        raise RuntimeError("PG_PROVISIONER_URL is required in the trusted operations environment")

    factory = create_platform_session_factory()
    session = factory()
    provisioning_started = False
    tenant = None
    try:
        tenant = session.scalar(select(PlatformTenant).where(PlatformTenant.slug == slug))
        if tenant is None:
            tenant_id = str(uuid.uuid4())
            database_name, database_role = allocate_tenant_identifiers(tenant_id)
            tenant = PlatformTenant(
                id=tenant_id,
                slug=slug,
                display_name=display_name,
                database_name=database_name,
                database_role=database_role,
                status="PROVISIONING",
            )
            session.add(tenant)
            session.commit()
            session.refresh(tenant)
            provisioning_started = True
        elif tenant.status in {"ACTIVE", "SUSPENDED"}:
            raise RuntimeError(
                f"Tenant '{slug}' is {tenant.status}; refusing to provision or reactivate it"
            )
        else:
            tenant.display_name = display_name
            mark_tenant_state(session, tenant, "PROVISIONING")
            provisioning_started = True

        tenant_url = ensure_tenant_database(
            tenant.id,
            tenant.database_name,
            tenant.database_role,
            provisioner_url,
        )
        mark_tenant_state(session, tenant, "PENDING_MIGRATION")

        environment = os.environ.copy()
        environment["DATABASE_URL"] = tenant_url
        subprocess.run(
            ["alembic", "upgrade", "head"],
            cwd=ROOT,
            env=environment,
            check=True,
            timeout=900,
        )
        tenant.schema_revision = "head"
        mark_tenant_state(session, tenant, "ACTIVE")
        print(f"Tenant provisioned: id={tenant.id} slug={tenant.slug} status=ACTIVE")
        print("Database credentials are intentionally not printed.")
        return 0
    except Exception as exc:
        session.rollback()
        if provisioning_started and tenant is not None:
            try:
                mark_tenant_state(session, tenant, "FAILED", type(exc).__name__ + ": provisioning failed")
            except Exception:
                session.rollback()
        raise
    finally:
        session.close()
        factory.kw["bind"].dispose()


if __name__ == "__main__":
    raise SystemExit(main())
