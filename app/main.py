"""Enterprise Property Management System (EPMS) API application entry point."""
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.database import engine
from app.tenancy import dispose_platform_engine, dispose_tenant_engines
from app.routers import (
    access, auth, broadband, contracts, device_gateway, dormitory, finance_reconciliation, maintenance, organizations, payments, persons, rooms, utilities, resource_access, platform_billing, tenant_members, tenant_devices, platform_admin, visitors, parking,
)

app = FastAPI(
    title="企业级综合物业管理系统 API",
    description=(
        "Enterprise Property Management System (EPMS). "
        "Supports residential property, corporate dormitories, enterprise campuses, "
        "commercial property and rental property operations. "
        "PostgreSQL is the only supported database."
    ),
    version="1.2.0",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID", "X-Access-Device-Key", "X-Device-Key"],
)
for router in (
    auth.router, organizations.router, rooms.router, persons.router, contracts.router,
    access.router, utilities.router, broadband.router, payments.router,
):
    app.include_router(router)
app.include_router(dormitory.router)
app.include_router(finance_reconciliation.router)
app.include_router(maintenance.router)
app.include_router(visitors.router)
app.include_router(parking.router)
app.include_router(resource_access.router)
app.include_router(platform_billing.router)
app.include_router(tenant_members.router)
app.include_router(tenant_devices.router)
app.include_router(device_gateway.router)
app.include_router(platform_admin.router)


@app.on_event("shutdown")
def shutdown_database_pools():
    dispose_tenant_engines()
    dispose_platform_engine()
    engine.dispose()


@app.get("/", tags=["health"])
def root():
    return {
        "status": "ok",
        "service": "enterprise-property-management-system",
        "product": "企业级综合物业管理系统",
        "database": "postgresql",
    }


@app.get("/health/live", tags=["health"])
def liveness():
    return {"status": "alive"}


@app.get("/health/ready", tags=["health"])
def readiness():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
            version = int(connection.execute(text("SHOW server_version_num")).scalar_one())
            if version < 180000:
                raise HTTPException(status_code=503, detail="PostgreSQL 18 or newer is required")
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="Database unavailable") from exc
    return {"status": "ready", "database": "postgresql", "server_version_num": version}
