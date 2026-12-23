# EPMS Deployment Architecture (Single-Server Baseline)

## Status and scope

This document defines the first implementation baseline for a Debian 13 single-server deployment. It is a deployment foundation, not a claim that EPMS is production-ready. The current application remains an early API prototype. Tenant control-plane/data-plane separation, tenant database provisioning, production authentication/RBAC, a background worker, TLS automation, backup/restore automation, and a tested installer are separate acceptance gates.

## Supported baseline

- Host OS: Debian 13 (Trixie), amd64 initially.
- Runtime: Docker Engine and Docker Compose plugin.
- Database: PostgreSQL 18; PostgreSQL 16/17 and SQLite are not supported by this deployment baseline.
- API: Python 3.12+, FastAPI, SQLAlchemy 2, Alembic.
- Reverse proxy: Nginx container.
- Initial access mode: HTTP on port 80 for installation and controlled validation only. Public production use requires a configured domain and HTTPS.
- Persistent storage: named PostgreSQL volume plus host-managed upload and backup directories when those features are introduced.

## Container topology

- `nginx`: the only published application container; binds host TCP/80 and proxies to `api:8000`.
- `api`: FastAPI; reachable only on the private Docker backend network; no host-published port.
- `migrate`: one-shot Alembic migration container; runs after PostgreSQL readiness and before API startup.
- `db`: PostgreSQL 18; no host-published port; persistent named volume.
- `epms_edge`: Nginx-facing bridge network.
- `epms_backend`: internal Docker network for Nginx-to-API and API-to-database traffic.

Redis and a separate worker are intentionally not included until application code has a real queue/cache contract. Adding unused infrastructure would not provide production capability.

## Host ports

| Port | Purpose | Exposure |
|---|---|---|
| TCP 22 | SSH administration | Restrict to operator IP/VPN |
| TCP 80 | Nginx HTTP / future ACME HTTP-01 | Open only when required |
| TCP 443 | Nginx HTTPS | Enable with domain/TLS implementation |
| TCP 5432 | PostgreSQL | Never publish to host/public network |
| TCP 6379 | Redis (if added later) | Never publish to host/public network |
| TCP 8000 | FastAPI | Docker-internal only |

Docker-published ports can interact with host firewall rules in ways that bypass ordinary UFW expectations. Do not publish database/cache/API ports. Validate the effective nftables/iptables and Docker forwarding rules from an external host before release.

## Environment and secrets

- Copy `.env.example` to a root-owned deployment `.env` outside the repository.
- Set mode 0600 and generate `POSTGRES_PASSWORD` from a cryptographically secure random generator.
- The Compose URL construction assumes a hex-only generated password, avoiding URI-reserved characters.
- Never commit `.env`, production credentials, TLS private keys, or backup encryption keys.
- Do not use built-in fallback database passwords. The application now requires an explicit `DATABASE_URL`.
- A later installer must create secrets atomically, avoid printing them, and refuse to overwrite existing secrets without an explicit recovery workflow.

## PostgreSQL volume

PostgreSQL 18 official images use the versioned data layout under `/var/lib/postgresql`; the Compose volume is mounted at `/var/lib/postgresql`. Do not mount the PG18 volume at the pre-18 `/var/lib/postgresql/data` path. Before changing a major version, use a documented PostgreSQL major-upgrade procedure; never point a new major image at an old major data directory.

## Domain and TLS

The current Nginx config is an HTTP bootstrap configuration and does not terminate TLS. Do not expose this mode as the production user-facing service. The domain configuration phase must:
1. Verify DNS A/AAAA records and external reachability.
2. Add a reviewed TLS server configuration and certificate/key mounts.
3. Publish TCP/443 only after a valid configuration is installed.
4. Configure HTTP-to-HTTPS redirect and renewal hooks.
5. Test renewal and certificate reload.
6. Verify trusted proxy headers and secure cookie settings in the application.

## Database topology limitation

The current schema is still a single prototype database. This deployment commit does not pretend that Database-per-Tenant already exists. The next database architecture phase must introduce:
- a platform control database for super-admin identity, tenant registry, licensing and platform audit;
- independently provisioned tenant databases;
- separate platform and tenant database credentials;
- trusted tenant resolution (never from an untrusted client-supplied database name);
- tenant-scoped migration, backup, restore, credential rotation and isolation tests.

Do not place production customer data into the prototype until these controls and application authorization are implemented.

## Operational acceptance gates

A release is not production-ready until all of the following are demonstrated on a clean Debian 13 host:
- PostgreSQL server reports version number >= 180000.
- Migrations complete from an empty database and a supported prior schema.
- API is healthy behind Nginx and TCP/8000 is unreachable from outside Docker.
- TCP/5432 and TCP/6379 are not externally reachable.
- Domain HTTPS, renewal, redirect and security headers pass.
- Authentication, super-admin isolation, tenant isolation and object-level authorization pass.
- Database and upload backup can be restored to a separate test instance.
- Upgrade and failed-upgrade recovery are tested.
- Disk, memory, logs, backup retention and alerting are bounded and monitored.

## Initial server sizing

The initial purchase target is 8 vCPU, 32 GB RAM and 500 GB NVMe, subject to load testing. A 4 vCPU / 8 GB / 100 GB host is suitable only for development and limited validation. These are planning estimates, not measured capacity guarantees.
