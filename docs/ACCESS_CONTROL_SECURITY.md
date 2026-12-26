# Access control API security

## Credential administration

The tenant API authenticates callers with the normal tenant-scoped Bearer access token. Credential issuance, listing, revocation and access-log queries are additionally restricted by the caller's organization read/write grants.

A credential must bind a person and room in the same organization. Credential codes are unique inside each tenant database. The tenant migration refuses to add the unique constraint if duplicate legacy codes exist; resolve those duplicates explicitly before retrying the migration.

## Device attempt endpoint

`POST /access/attempt` is a tenant-routed endpoint. It therefore requires the normal tenant Bearer token to select and authorize the tenant database, and also requires the dedicated `X-Access-Device-Key` header.

Configure `EPMS_ACCESS_DEVICE_API_KEY` with at least 32 cryptographically random bytes (64 hexadecimal characters recommended). Keep it separate from the JWT, platform database, and tenant database secrets. If it is missing or shorter than 32 characters, the endpoint fails closed with HTTP 503. A missing or incorrect header returns HTTP 401.

The current key is a shared integration secret for the device gateway. It is not per-device credential management, does not provide key rotation or per-device revocation, and does not itself operate physical relay/door hardware. Those capabilities require a later device registry / gateway integration phase. Do not expose this shared secret in a browser or mobile client; place it only in a trusted gateway or server-side device integration.

Unknown credential values are not copied into access-denial log notes.
