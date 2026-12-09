#!/bin/bash
# Creates the databases for Airflow and Metabase (in the postgres-meta container).
# It runs only once: the very first time the container starts with an empty volume.
# These are kept apart from the sales database, so Airflow keeps running if that one is down.
set -euo pipefail

# Create a user and a database owned by that user (skip them if they already exist).
create_db() {
  local db="$1" user="$2" password="$3"
  echo "Creating role '${user}' and database '${db}'"
  psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres <<-SQL
    DO \$\$
    BEGIN
      IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '${user}') THEN
        CREATE ROLE "${user}" LOGIN PASSWORD '${password}';
      END IF;
    END
    \$\$;
    SELECT 'CREATE DATABASE "${db}" OWNER "${user}"'
    WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = '${db}')\gexec
SQL
}

create_db "$AIRFLOW_DB_NAME"  "$AIRFLOW_DB_USER"  "$AIRFLOW_DB_PASSWORD"
create_db "$METABASE_DB_NAME" "$METABASE_DB_USER" "$METABASE_DB_PASSWORD"
