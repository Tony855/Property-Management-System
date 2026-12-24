#!/bin/bash
set -Eeuo pipefail

: "${EPMS_PLATFORM_DB:?EPMS_PLATFORM_DB is required}"
: "${EPMS_PLATFORM_USER:?EPMS_PLATFORM_USER is required}"
: "${EPMS_PLATFORM_PASSWORD:?EPMS_PLATFORM_PASSWORD is required}"
: "${EPMS_DEFAULT_TENANT_DB:?EPMS_DEFAULT_TENANT_DB is required}"
: "${EPMS_DEFAULT_TENANT_USER:?EPMS_DEFAULT_TENANT_USER is required}"
: "${EPMS_DEFAULT_TENANT_PASSWORD:?EPMS_DEFAULT_TENANT_PASSWORD is required}"
: "${EPMS_PROVISIONER_USER:?EPMS_PROVISIONER_USER is required}"
: "${EPMS_PROVISIONER_PASSWORD:?EPMS_PROVISIONER_PASSWORD is required}"

psql --set=ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres \
  --set=platform_db="$EPMS_PLATFORM_DB" \
  --set=platform_user="$EPMS_PLATFORM_USER" \
  --set=platform_password="$EPMS_PLATFORM_PASSWORD" \
  --set=tenant_db="$EPMS_DEFAULT_TENANT_DB" \
  --set=tenant_user="$EPMS_DEFAULT_TENANT_USER" \
  --set=tenant_password="$EPMS_DEFAULT_TENANT_PASSWORD" \
  --set=provisioner_user="$EPMS_PROVISIONER_USER" \
  --set=provisioner_password="$EPMS_PROVISIONER_PASSWORD" <<'SQL'
SELECT format('CREATE ROLE %I LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD %L',
              :'platform_user', :'platform_password') \gexec
SELECT format('CREATE DATABASE %I OWNER %I ENCODING %L TEMPLATE template0',
              :'platform_db', :'platform_user', 'UTF8') \gexec
SELECT format('REVOKE CONNECT, TEMPORARY ON DATABASE %I FROM PUBLIC', :'platform_db') \gexec
SELECT format('GRANT CONNECT ON DATABASE %I TO %I', :'platform_db', :'platform_user') \gexec

SELECT format('CREATE ROLE %I LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD %L',
              :'tenant_user', :'tenant_password') \gexec
SELECT format('CREATE DATABASE %I OWNER %I ENCODING %L TEMPLATE template0',
              :'tenant_db', :'tenant_user', 'UTF8') \gexec
SELECT format('REVOKE CONNECT, TEMPORARY ON DATABASE %I FROM PUBLIC', :'tenant_db') \gexec
SELECT format('GRANT CONNECT ON DATABASE %I TO %I', :'tenant_db', :'tenant_user') \gexec

SELECT format('CREATE ROLE %I LOGIN CREATEDB CREATEROLE NOSUPERUSER PASSWORD %L',
              :'provisioner_user', :'provisioner_password') \gexec
SQL
