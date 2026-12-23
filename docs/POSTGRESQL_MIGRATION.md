# PostgreSQL-only database transition

PostgreSQL 16+ is the only supported backend. Application startup rejects SQLite URLs. CI runs Alembic and integration tests against PostgreSQL.

## Deployment
1. Back up any existing SQLite file and verify the backup.
2. Provision PostgreSQL and a dedicated application database role.
3. Set DATABASE_URL through the deployment secret store.
4. Run alembic upgrade head.
5. Start API workers only after migration succeeds.
6. Verify /health/ready, row counts and application smoke tests.

## Existing SQLite data
The initial Alembic revision creates the PostgreSQL schema; it does not import old data. Do not delete or modify the original SQLite file. Real data migration requires a separate controlled operation with table counts, foreign-key validation, monetary totals, duplicate checks and rollback rehearsal.

## Rollback
Take a PostgreSQL backup before each release. Do not automatically downgrade production schemas. Keep the pre-cutover SQLite backup read-only until the PostgreSQL dataset is reconciled and accepted.
