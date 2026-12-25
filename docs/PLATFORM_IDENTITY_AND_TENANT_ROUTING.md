# Platform identity and tenant routing foundation

This release adds a separate control-plane identity model and the first
request-scoped tenant routing primitives.

## Identity model

- `platform_users` stores platform login identities and password hashes.
- `platform_memberships` binds users to tenants with one of
  `TENANT_OWNER`, `TENANT_ADMIN`, `PROPERTY_MANAGER`, `STAFF`, or `VIEWER`.
- `is_platform_super_admin` is a platform-wide privilege, not a tenant role.
- Access tokens are short-lived HS256 JWTs containing only the user subject and
  selected tenant ID. The API rechecks user, tenant status, and membership in
  PostgreSQL for every tenant-context resolution.

## Initial platform administrator

After the platform Alembic migration has completed, create a platform user
interactively (the password is not accepted on the command line):

```bash
docker compose run --rm --no-deps api python scripts/create_platform_user.py \
  --username platform-admin --super-admin
```

The `api` Compose service supplies the platform database URL and reaches
PostgreSQL on the private backend network. Keep the JWT signing key and tenant master
key in the protected deployment secret store; never commit real values.

## Token and tenant connection behavior

- `POST /auth/token` requires username, password, and tenant slug.
- Suspended/provisioning/failed tenants cannot receive access tokens.
- A normal user must have an active membership in the selected tenant.
- A platform super administrator can select any ACTIVE tenant.
- Tenant routing uses the signed token claim only; arbitrary
  `X-Tenant-ID`, query-string, or request-body values are not routing inputs.
- Tenant database credentials are derived from the tenant master key.
- The API derives the target connection URL from its ordinary database URL
  host/port template. It does not receive the CREATEROLE/CREATEDB provisioner
  credentials.
- Tenant SQLAlchemy pools are bounded by an LRU engine cache; request sessions
  are closed in dependency teardown.

## Important rollout boundary

The legacy business routers still use the bootstrap `get_db` dependency in
this release. The new `get_tenant_db` dependency is implemented and tested as
the next migration target, but it is **not yet wired into all business routers**.
Do not expose this release as a production multi-tenant service until every
business router has been migrated to tenant-scoped sessions and its role-level
authorization policy has been verified. The default bootstrap database remains
a legacy compatibility path only.


## Business API enforcement status

All eight existing business router modules now import the same
`get_tenant_db` dependency instead of the legacy global `get_db` dependency:
organizations, buildings/rooms, persons, contracts/invoices, access control,
utilities, broadband, and payments. Consequently each business request must
present a valid bearer token, and the API resolves its database from the signed
tenant claim after rechecking platform user, tenant state, and membership.

The initial role policy is deny-by-default for writes:
- Every active tenant role can read tenant resources.
- Tenant owner, tenant admin, property manager, and staff can write ordinary
  operational resources.
- Financial writes and access-credential issue/revoke operations require
  tenant owner, tenant admin, or property manager.
- Viewer is read-only.
- Platform super administrators bypass tenant-role restrictions only after
  platform identity and active tenant checks have succeeded.

The broadband subscription status GET endpoint is observational and no longer
persists an expiry transition during a read request.

The API dependency uses request-scoped SQLAlchemy sessions and closes them in
dependency teardown. The platform database is queried again for tenant status
before opening the tenant connection. Existing integration-test fixtures
override the new tenant dependency explicitly; security tests separately check
that a request without a bearer token is rejected.

This is a first-pass role matrix, not a completed business authorization audit.
Object-level policies (for example, restricting a property manager to assigned
buildings) and dedicated device/service identities still require separate
implementation before production rollout.
