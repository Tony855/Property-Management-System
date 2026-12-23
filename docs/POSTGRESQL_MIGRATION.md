# PostgreSQL-only database transition

PostgreSQL 16+ is the only supported backend. Application startup rejects SQLite URLs. CI runs Alembic and integration tests against PostgreSQL.

## Deployment
1. Back up any existing SQLite file and verify the backup.
2. Provision PostgreSQL and a dedicated application database role.
3. Set DATABASE_URL through the deployment secret store.
4. Run alembic upgrade head.
5. Start API workers only after migration succeeds.
6. Verify /health/ready, row counts and application smoke tests.

## Importing retained SQLite data
The initial Alembic revision creates the PostgreSQL schema but does not import old data. A guarded importer is available at scripts/migrate_sqlite_to_postgresql.py. It is dry-run by default, requires the PostgreSQL application tables to be empty, checks source/target column compatibility, copies rows in foreign-key dependency order in one PostgreSQL transaction, and verifies row counts. PostgreSQL foreign keys reject orphaned source records. It never modifies the source SQLite file.

Example:
- Set LEGACY_SQLITE_URL to the backed-up SQLite file URL.
- Set DATABASE_URL to the PostgreSQL destination.
- Run alembic upgrade head.
- Run python scripts/migrate_sqlite_to_postgresql.py for a dry run.
- Review the counts and resolve any schema or data-integrity mismatch.
- Run python scripts/migrate_sqlite_to_postgresql.py --apply only after approval and backup.

The importer intentionally refuses schema drift rather than guessing how to map legacy columns. Do not use it as a substitute for a rehearsed production cutover.

## Rollback
Take a PostgreSQL backup before each release. Do not automatically downgrade production schemas. Keep the pre-cutover SQLite backup read-only until the PostgreSQL dataset is reconciled and accepted.
