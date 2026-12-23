# PostgreSQL 18+ database standard

PostgreSQL 18 or newer is the only supported database engine. Runtime connection initialization and Alembic online migrations reject older major versions. CI and Docker Compose both run PostgreSQL 18.

## Deployment
1. Provision PostgreSQL 18+ with a dedicated application role and SCRAM-SHA-256 password authentication.
2. Set DATABASE_URL through the deployment secret store.
3. Run alembic upgrade head.
4. Start API workers only after migrations succeed.
5. Verify /health/ready, row counts and application smoke tests.

## Backup and restore
Use PostgreSQL-native tools such as pg_dump, pg_restore and pg_basebackup. Keep backups encrypted, test restores regularly, and document recovery point and recovery time objectives. Never commit database data directories or production dumps to the source repository.

## Docker data layout
The official PostgreSQL 18+ image uses /var/lib/postgresql as its volume mount and a major-version-specific data subdirectory. The Compose project uses a dedicated pms_pg18_data volume. Do not mount an older major-version data directory directly into PostgreSQL 18. Use pg_upgrade or logical dump/restore for major-version upgrades.

## Schema lifecycle
All schema changes are Alembic revisions. Do not use Base.metadata.create_all in application startup or manually mutate production schemas. Take a verified backup before every production migration; avoid automatic production downgrades.
