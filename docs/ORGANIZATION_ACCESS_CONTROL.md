# Organization-scoped access control

This change introduces tenant-local grants for organization boundaries.

## Implemented in this batch

- `organization_access_grants` assigns a tenant user read and/or write access to one organization.
- `TENANT_OWNER` and `TENANT_ADMIN` retain tenant-wide organization access.
- `PROPERTY_MANAGER`, `STAFF`, and `VIEWER` are limited to explicit grants.
- Organization listing, organization detail/headcount, building listing/creation, and room listing/detail/creation enforce the grant.
- Grant create/update/revoke operations are restricted to tenant owners/admins and written to `security_audit_events` in the same database transaction.
- Inaccessible organization identifiers return 404 to avoid confirming resource existence.

## Deliberate boundaries

This is the first object-scope enforcement slice, not a claim that every EPMS endpoint is now organization-scoped. Person, contract, utility, broadband, payment, and access-log endpoints still need their related organization/room ownership checks in subsequent batches. The audit table currently records grant lifecycle actions; it is not yet a complete immutable audit trail for every financial or operational mutation.

Device authentication and the complete platform-super-admin tenant lifecycle API are also separate follow-up work.

## Migration

Tenant migration: `0002_organization_access_control`, after `0001_initial_postgresql`.

Existing organizations are not automatically granted to non-admin users. Tenant owners/admins must explicitly assign grants. This is intentional fail-closed behavior.
