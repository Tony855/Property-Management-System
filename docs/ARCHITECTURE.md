# Property Management — Independent SaaS Architecture

## Product boundary
Property Management is an independently deployable property operations SaaS. It owns its frontend, backend API, PostgreSQL schema, identity and access control, tenant context, migrations, configuration, observability, backups, release process and operational documentation. It does not import or call Rental or Hotel business modules. Integration is through authenticated versioned APIs or signed events.

## Control plane and data plane
The platform Super Admin is a separate control plane. It owns platform operator identities, tenant registry and lifecycle, plans and entitlements, subscription state, platform-wide audit events, operational health and support workflows. It must not query tenant business tables through ordinary Property APIs.

Property tenant databases form the data plane and own projects, buildings, units, owners, residents, fees, invoices, payments, maintenance, notices, access and utilities. Control-plane credentials and tenant credentials are separate. Tenant connection resolution is server-side, allow-listed and audited. A standalone Property deployment may use a local tenant bootstrap adapter without requiring another product runtime or database.

## Runtime architecture
- Python 3.12+; FastAPI; SQLAlchemy 2; PostgreSQL 16+ only.
- SQLite is not a supported runtime, development or test backend.
- Alembic is the only schema migration mechanism; application startup never calls Base.metadata.create_all.
- Compose waits for PostgreSQL readiness, applies migrations, then starts API workers.
- Stateless API workers; durable idempotent background jobs.
- Versioned APIs and explicit service/repository boundaries.
- Containers run non-root; secrets are injected at runtime.

## Multi-tenancy
The target isolation model is database-per-tenant. Tenant selection derives from verified authentication context and a trusted registry. Never trust tenant IDs, database names, hosts or connection strings supplied by a browser. Credentials live in a secret manager or encrypted secret store. Pools are bounded, tenant-scoped and invalidatable. Cross-tenant denial is tested at repository and API layers.

## Identity and authorization
Property owns tenant-facing authentication and authorization. The platform control plane owns separate Super Admin identities and permissions. Required controls include secure password hashing, short-lived tokens or sessions, refresh rotation, logout/revocation, login throttling, optional MFA, account lifecycle and immutable audit logging. Authorization is enforced server-side.

## Financial invariants
Money uses integer minor units or fixed-precision NUMERIC. Currency is explicit per tenant and invoice. Payment/refund transitions are transactional and state-machine controlled. Payment records are immutable; corrections use reversals/refunds. Idempotency keys protect invoice generation, payment capture and webhook processing. A transaction hash is evidence, not proof of settlement.

## Deployment independence
The repository owns its Dockerfile, Compose, environment contract, health/readiness endpoints, migrations, backup/restore scripts, CI, release notes and upgrade procedure. The existing prototype is retained as a migration source and must not be represented as production-ready while security and domain boundaries are incomplete.
