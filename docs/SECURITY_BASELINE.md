# Security Baseline and Known Prototype Gaps

The current repository is an early API prototype, not a production-ready SaaS. The following gaps were confirmed by initial source inspection and are tracked for remediation.

## Confirmed gaps

1. `app/main.py` invokes `Base.metadata.create_all(bind=engine)` at import/startup. This bypasses controlled migration history and can create schema drift.
2. CORS allows every origin, method and header. Production origins must be explicit and credential behavior must be deliberate.
3. README explicitly states that application authentication and authorization are not implemented. All business routes therefore require an authentication and authorization layer before production exposure.
4. The current model combines property, rental, company and dormitory organization types. The Property product must define a narrower property domain and move rental/hotel/company-only behavior out of scope.
5. Current Docker Compose contains a fixed example database password. Production deployment must require externally supplied secrets and reject known example values.
6. Current API startup and database wiring do not establish database-per-tenant isolation.
7. Monetary fields include SQLAlchemy `Float` for room area (appropriate for area), while money uses Numeric in the existing model; business services still require audit for float conversion, rounding, concurrency and payment state transitions.

## Required controls before production

- Authentication and product-specific RBAC.
- Tenant identity derived from verified server-side context.
- Database-per-tenant credentials and bounded connection pools.
- Alembic migrations with forward/rollback strategy.
- Explicit CORS, trusted proxy and secure cookie configuration.
- Rate limiting and abuse protection.
- Object-level access checks and audit trail.
- Transactional and idempotent financial workflows.
- Secret management and non-root deployment.
- Backup encryption, tenant-scoped restore and restore drills.

## Handling

Do not expose this prototype to the public internet with write access until the authentication, authorization and tenant isolation gates are implemented. Keep existing data intact while the replacement architecture is developed.
