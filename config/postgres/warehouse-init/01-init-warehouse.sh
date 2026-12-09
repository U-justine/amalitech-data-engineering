#!/bin/bash
# Sets up the sales database (in the warehouse-primary container).
# It runs only once: the very first time the container starts with an empty volume.
#
# It creates three users, each allowed to do only what it needs:
#   warehouse   can read and write. Airflow uses it to load data.
#   analyst     can only read. Metabase uses it to draw the dashboards.
#   replicator  can only copy data to the replica.
set -euo pipefail

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$WAREHOUSE_DB_NAME" <<-SQL
  CREATE ROLE "${WAREHOUSE_DB_USER}" LOGIN PASSWORD '${WAREHOUSE_DB_PASSWORD}';
  CREATE ROLE "${ANALYST_DB_USER}"   LOGIN PASSWORD '${ANALYST_DB_PASSWORD}';
  CREATE ROLE "${REPLICATION_USER}"  LOGIN REPLICATION PASSWORD '${REPLICATION_PASSWORD}';

  -- health monitoring needs pg_stat_replication / pg_replication_slots
  GRANT pg_monitor TO "${WAREHOUSE_DB_USER}";

  GRANT CONNECT, TEMPORARY, CREATE ON DATABASE "${WAREHOUSE_DB_NAME}" TO "${WAREHOUSE_DB_USER}";
  GRANT CONNECT ON DATABASE "${WAREHOUSE_DB_NAME}" TO "${ANALYST_DB_USER}";

  CREATE SCHEMA IF NOT EXISTS analytics AUTHORIZATION "${WAREHOUSE_DB_USER}";
  GRANT USAGE ON SCHEMA analytics TO "${ANALYST_DB_USER}";
  ALTER DEFAULT PRIVILEGES FOR ROLE "${WAREHOUSE_DB_USER}" IN SCHEMA analytics
    GRANT SELECT ON TABLES TO "${ANALYST_DB_USER}";
  ALTER ROLE "${ANALYST_DB_USER}" SET default_transaction_read_only = on;
SQL

# Allow the replica to connect and copy the data (with a password).
echo "host replication ${REPLICATION_USER} all scram-sha-256" >> "$PGDATA/pg_hba.conf"
echo "Warehouse primary initialised"
