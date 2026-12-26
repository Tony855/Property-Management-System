"""Run the EPMS platform and tenant daily lifecycle jobs.

Required environment:
  PLATFORM_DATABASE_URL
  DATABASE_URL (tenant connection template)
  EPMS_TENANT_SECRET_KEY (256-bit hex key)
"""
import json
import logging
import os
from datetime import datetime, timezone

from sqlalchemy import create_engine, event, select, text
from sqlalchemy.orm import sessionmaker

from app.broadband_lifecycle import expire_broadband_subscriptions
from app.platform_billing import run_subscription_lifecycle
from app.platform_database import create_platform_engine
from app.platform_models import PlatformTenant
from app.postgresql import require_postgresql_18
from app.tenancy import platform_session
from app.tenant_provisioning import build_tenant_database_url, derive_tenant_password

logger = logging.getLogger("epms.scheduler")
ADVISORY_LOCK_KEY = 721905260126



def _run_tenant_broadband_expiry(tenant, database_template, master_key, as_of):
    """Run one tenant's expiry sweep with an isolated engine/session."""
    engine = None
    tenant_db = None
    try:
        password = derive_tenant_password(tenant.id, master_key)
        tenant_url = build_tenant_database_url(
            database_template, tenant.database_name,
            tenant.database_role, password,
        )
        engine = create_engine(
            tenant_url, pool_pre_ping=True, pool_size=1,
            max_overflow=0, pool_timeout=20,
        )
        event.listen(engine, "engine_connect", require_postgresql_18)
        tenant_factory = sessionmaker(
            bind=engine, autoflush=False, autocommit=False,
            expire_on_commit=False,
        )
        tenant_db = tenant_factory()
        return expire_broadband_subscriptions(tenant_db, as_of=as_of)
    finally:
        if tenant_db is not None:
            tenant_db.close()
        if engine is not None:
            engine.dispose()


def run_daily_jobs(now=None):
    now = now or datetime.now(timezone.utc)
    summary = {
        "started_at": now.isoformat(),
        "platform": None,
        "tenants": [],
        "errors": [],
    }
    platform_db = platform_session()
    connection = platform_db.connection()
    locked = False
    try:
        locked = bool(connection.execute(
            text("SELECT pg_try_advisory_lock(:lock_key)"),
            {"lock_key": ADVISORY_LOCK_KEY},
        ).scalar_one())
        if not locked:
            summary["skipped"] = "another scheduler instance holds the advisory lock"
            return summary

        try:
            summary["platform"] = run_subscription_lifecycle(
                platform_db, now=now, actor_id="system-scheduler"
            )
            platform_db.commit()
        except Exception:
            platform_db.rollback()
            logger.exception("Platform subscription lifecycle failed")
            summary["errors"].append({"scope": "platform", "error": "platform lifecycle failed"})
            raise

        database_template = os.getenv("DATABASE_URL", "")
        if not database_template:
            raise RuntimeError("DATABASE_URL is required as the tenant database connection template")
        master_key = os.getenv("EPMS_TENANT_SECRET_KEY", "")
        if len(bytes.fromhex(master_key)) < 32:
            raise RuntimeError("EPMS_TENANT_SECRET_KEY must contain at least 256 bits")

        tenants = platform_db.execute(
            select(PlatformTenant)
            .where(PlatformTenant.status.in_(("ACTIVE", "SUSPENDED")))
            .order_by(PlatformTenant.id)
        ).scalars().all()

        for tenant in tenants:
            try:
                suspended = _run_tenant_broadband_expiry(
                    tenant, database_template, master_key, now.date()
                )
                summary["tenants"].append({
                    "tenant_id": tenant.id,
                    "expired_broadband_subscriptions": suspended,
                    "status": "success",
                })
            except Exception:
                logger.exception("Tenant scheduled job failed for tenant_id=%s", tenant.id)
                summary["tenants"].append({
                    "tenant_id": tenant.id,
                    "status": "failed",
                })
                summary["errors"].append({
                    "scope": "tenant",
                    "tenant_id": tenant.id,
                    "error": "tenant lifecycle job failed",
                })

        summary["finished_at"] = datetime.now(timezone.utc).isoformat()
        return summary
    finally:
        if locked:
            try:
                connection.execute(
                    text("SELECT pg_advisory_unlock(:lock_key)"),
                    {"lock_key": ADVISORY_LOCK_KEY},
                )
            except Exception:
                logger.exception("Failed to release scheduler advisory lock")
        platform_db.close()


def main():
    logging.basicConfig(
        level=os.getenv("EPMS_SCHEDULER_LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    result = run_daily_jobs()
    print(json.dumps(result, ensure_ascii=False, default=str))
    if result.get("errors"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
