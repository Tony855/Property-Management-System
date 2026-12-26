# Verified tenant member invitations

Tenant administrators may invite an existing global platform account into their tenant without learning or setting that account's password.

## Flow

1. An authenticated tenant owner/admin calls `POST /tenant/members/invitations` with the existing account username and an allowed role (`PROPERTY_MANAGER`, `STAFF`, or `VIEWER`).
2. The API generates a high-entropy, single-use invitation token. The raw token is returned once; only its SHA-256 digest is stored. Share it with the intended account holder through a trusted private channel.
3. The intended account holder authenticates independently through `POST /auth/platform-token` using their existing platform username and password. This short-lived token proves the global identity and is not a tenant-scoped token.
4. The account holder submits the invitation token to `POST /tenant/members/invitations/{id}/accept`. The API requires both the invitation secret and an authenticated platform identity whose username matches the invitation target.
5. Acceptance locks the invitation and tenant subscription, checks expiry, tenant status, membership uniqueness and the current user quota, then creates/reactivates the restricted membership and consumes the invitation in one transaction.

## Security properties

- Existing users cannot be attached by username alone; the previous `POST /tenant/members` path continues to reject existing global identities.
- The invitation token is stored only as a SHA-256 digest and is compared in constant time.
- Tokens expire (default 72 hours; maximum 7 days), are one-time, and can be revoked by tenant administrators.
- A partial unique index prevents more than one pending invitation for the same tenant/account.
- Invitation acceptance is bound to the authenticated global account; a different account receives 403 and cannot consume the invite.
- Only `PROPERTY_MANAGER`, `STAFF`, and `VIEWER` can be granted. Tenant owner/admin and platform super-admin roles cannot be assigned through invitations.
- Acceptance serializes on the tenant subscription row and rechecks `max_users`; invitation creation does not reserve quota.
- Creation, acceptance and revocation are recorded in platform audit logs. Raw invitation tokens are never written to audit details.
- The platform identity token is short-lived (10 minutes) and cannot be used as a tenant API token.

Production deployment should rate-limit `/auth/platform-token` at the API gateway and deliver invitation tokens only over a trusted private channel. The platform identity token is a proof of account authentication, not an email/SMS verification mechanism; add a verified contact channel before relying on invitations for high-assurance identity proof.
