# Property Management — Delivery Roadmap

## Stage 0 — Repository and prototype audit
- Inventory all routes, models, transactions, database behavior and tests.
- Identify legacy rental/company/dormitory concepts that do not belong to Property.
- Record security and data-integrity findings with file/line evidence.
- Preserve the current prototype and its data; no destructive schema reset.

## Stage 1 — Secure application foundation
- Establish settings, structured logging, request IDs and error handling.
- Remove wildcard CORS and configure explicit origins.
- Remove startup schema creation; introduce Alembic migrations.
- Add health/live and readiness/database checks.
- Add non-root container runtime and production-safe environment validation.
- Add CI for lint, type checks, unit tests and dependency audit.

## Stage 2 — Identity, authorization and tenant isolation
- Implement authentication, password hashing, session/token lifecycle and rate limits.
- Implement Property-specific RBAC and object-level authorization.
- Introduce trusted tenant resolution and database-per-tenant connection management.
- Add cross-tenant denial and credential isolation tests.

## Stage 3 — Property core domain
- Projects, buildings, floors, units, common areas.
- Owners, residents, occupants and relationships.
- Staff and operational permissions.
- Audit trail and soft-delete/lifecycle rules.

## Stage 4 — Property financial domain
- Fee schedules and effective dates.
- Billing periods and idempotent invoice generation.
- Receipts, partial payments, refunds and reversals.
- Reconciliation and financial reports.
- Concurrency and immutable-ledger tests.

## Stage 5 — Operations
- Maintenance requests and work orders.
- Notices and communications.
- Utilities and meter readings.
- Parking, visitors and facilities.
- External access-control integration contracts.

## Stage 6 — Product frontend and API completeness
- Responsive staff console and resident portal.
- API contract, pagination, filtering and export.
- Accessibility and localization.
- End-to-end workflows.

## Stage 7 — Production readiness
- Clean VM install, upgrade and rollback.
- Tenant backup/restore and restore drills.
- Load, soak and failure testing.
- Security review and dependency audit.
- Operational runbooks and release artifacts.

## Acceptance policy

A stage is complete only when code, tests, documentation and CI evidence are present. A passing unit suite alone does not establish production readiness. Do not migrate or delete legacy production data without an approved, rehearsed migration and rollback plan.
