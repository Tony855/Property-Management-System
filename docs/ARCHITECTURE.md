# Property Management — Independent SaaS Architecture

## Product boundary

Property Management is an independently deployable property operations SaaS. It owns its frontend, backend API, PostgreSQL schema, identity and access control, tenant context, migrations, configuration, observability, backups, release process, and operational documentation.

It does not import or call Rental, Hotel, or Super Admin business modules. Platform integration, when introduced, must use versioned authenticated APIs or signed events. The property product remains operable when those other products are unavailable.

## Product scope

- Property portfolios, projects, buildings, floors, units and common areas.
- Owners, residents, occupants and owner/unit relationships.
- Property fee rules, billing periods, invoices, receipts, refunds and reconciliation.
- Maintenance requests, work orders, assignment, SLA and completion evidence.
- Notices, announcements and resident communications.
- Access-control credential lifecycle and access event integration boundary.
- Utility meters, readings and utility charge calculation.
- Parking, visitor and facility management as separately scoped modules.
- Staff, roles, permissions, audit events and tenant-level settings.

Rental contracts and hotel reservations are not Property domain entities. Any future cross-product references must be external identifiers with explicit ownership and API contracts.

## Runtime architecture

- Python 3.12+; FastAPI; SQLAlchemy 2; PostgreSQL.
- Alembic is the only production schema migration mechanism. Application startup must never call `Base.metadata.create_all`.
- Stateless API workers; background work uses durable jobs and idempotent handlers.
- API versioning under `/api/v1`.
- Pydantic request/response schemas; explicit service and repository boundaries.
- OpenAPI contract and generated API documentation.
- Docker image runs as a non-root user; secrets are injected at runtime.

## Multi-tenancy and database isolation

The default SaaS isolation model is database-per-tenant. A tenant receives a dedicated PostgreSQL database and database principal. The control-plane integration is an adapter boundary only; the Property application must also support a standalone deployment with locally configured tenant bootstrap.

Tenant selection is derived from verified authentication context and a trusted host/tenant registry. Never trust a tenant ID, database name, host, or connection string supplied by a browser request. Every request must fail closed if tenant resolution or database credential retrieval fails.

Database credentials are stored in a secret manager or encrypted secret store, never in source control or plaintext tenant metadata. Connection pools are bounded, tenant-scoped, invalidatable, and closed on shutdown. Cross-tenant isolation is tested at repository and API layers.

## Identity and authorization

Property owns its authentication and authorization boundary. Roles and permissions are product-specific. Required controls include secure password hashing, short-lived access tokens or server-side sessions, refresh rotation, logout/revocation, login throttling, optional MFA, account lifecycle, and audit logging.

Authorization must be enforced server-side at route and service boundaries. Object access must verify tenant ownership; hiding UI controls is not authorization. Administrative actions require explicit permissions and immutable audit records.

## Financial invariants

- Store money as integer minor units or fixed-precision NUMERIC; never binary floating point.
- Currency is explicit per tenant and invoice. USD is the initial default, not a hard-coded global assumption.
- Invoice/payment/refund transitions are transactional and state-machine controlled.
- Payment records are immutable; corrections use reversal/refund records.
- Idempotency keys protect invoice generation, payment capture and webhook processing.
- Cash receipt and external stablecoin transfer evidence are separate payment methods. A transaction hash is evidence, not proof of final settlement.
- Reconciliation must detect overpayment, duplicate payment, orphan transaction and balance mismatch.

## Deployment independence

The repository owns its Dockerfile, Compose example, environment contract, health/readiness endpoints, migrations, backup/restore scripts, CI, release notes and upgrade procedure. It must be installable without the legacy house-management-system repository.

## Shared infrastructure policy

Only technical primitives may be shared: telemetry conventions, message transport adapters, deployment tooling and API schema utilities. Property business models, repositories, billing rules, permissions and database tables remain owned by this repository. Shared packages must be versioned and optional; a shared service outage must not silently corrupt Property business transactions.

## Repository layout target

```text
app/
  api/v1/
  core/
  db/
  domain/
  repositories/
  schemas/
  services/
  workers/
alembic/
tests/
  unit/
  integration/
  security/
  e2e/
deploy/
docs/
scripts/
```

The existing prototype is retained as a migration source until the new domain and security boundaries pass regression tests. It must not be represented as production-ready while authentication, tenant isolation and migration safety are incomplete.
