# EPMS scheduler operations

## What runs

`python -m scripts.run_scheduled_jobs` performs one controlled daily sweep:

1. Acquires a PostgreSQL session-level advisory lock in `platform_control_db`; concurrent scheduler instances exit without duplicating work.
2. Evaluates platform SaaS subscription transitions (TRIAL/ACTIVE → PAST_DUE → GRACE_PERIOD → SUSPENDED), marks overdue platform invoices, and commits platform state/audit changes.
3. Enumerates tenant databases whose control-plane tenant status is ACTIVE or SUSPENDED. For each database, derives its login secret from `EPMS_TENANT_SECRET_KEY`, verifies PostgreSQL 18+, and persists suspension of expired prepaid broadband subscriptions.
4. Commits each tenant independently. A failure in one tenant is recorded and does not prevent processing the remaining tenants. Any tenant failure makes the command exit non-zero so monitoring can alert.

The task is idempotent: already-transitioned subscriptions and already-suspended broadband services are not changed again. The platform lifecycle is committed separately from each tenant database because there is no distributed transaction across the control plane and tenant databases.

## Environment

The service requires the same protected environment values as the API:

- `PLATFORM_DATABASE_URL`: platform control database PostgreSQL URL.
- `DATABASE_URL`: a PostgreSQL tenant connection URL used only as host/port/driver template; the scheduler replaces database, role, and password for each registered tenant.
- `EPMS_TENANT_SECRET_KEY`: at least 256 bits, hex encoded, matching the API's key.
- The application package and Python dependencies installed in the deployment virtual environment.

Never put secrets in the unit file, repository, command line, or logs. Store them in a root-owned environment file (for example `/etc/epms/epms.env`) with mode 0600 and grant read access only to the service account.

## systemd installation

The unit files assume this deployment layout:

- application checkout: `/opt/epms/current`
- virtual environment: `/opt/epms/venv`
- environment file: `/etc/epms/epms.env`
- service account: `epms:epms`

Adjust paths and ownership to match the actual installation. Then:

```sh
sudo install -d -o root -g epms -m 0750 /etc/epms
sudo install -o root -g epms -m 0640 /path/to/epms.env /etc/epms/epms.env
sudo install -o root -g root -m 0644 deploy/systemd/epms-scheduler.service /etc/systemd/system/
sudo install -o root -g root -m 0644 deploy/systemd/epms-scheduler.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now epms-scheduler.timer
```

The timer is scheduled for 19:15 UTC (02:15 Cambodia time) with a small randomized delay and `Persistent=true` to catch up after downtime.

## Validation and monitoring

- Run a manual one-shot first: `sudo systemctl start epms-scheduler.service`.
- Inspect result: `sudo systemctl status epms-scheduler.service`.
- Inspect logs: `sudo journalctl -u epms-scheduler.service --since today`.
- Confirm timer: `systemctl list-timers epms-scheduler.timer`.
- A successful run prints JSON containing platform transitions and per-tenant broadband expiry counts.
- Any tenant database failure exits non-zero and is visible in the journal; investigate the tenant ID and connectivity/schema state before retrying.
- Do not mark scheduler operations live until the unit is installed, enabled, and a successful run is observed on the target server.

## Safety

- This job does not create/drop databases, remove data volumes, or run migrations.
- It processes only registered ACTIVE/SUSPENDED tenants.
- The global advisory lock prevents overlapping scheduler processes.
- Platform and tenant commits are intentionally isolated; this is not a distributed transaction.
- The scheduler does not automatically generate platform subscription invoices. Invoice-generation policy and billing-period idempotency remain a separate finance batch.
