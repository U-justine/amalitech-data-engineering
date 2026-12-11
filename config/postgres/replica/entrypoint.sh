#!/bin/sh
# Starts the replica database (a live read-only copy of the primary).
#
# The first time: it copies the whole primary database with pg_basebackup.
# After that: it just starts. It follows the primary by itself, and keeps
# answering reads even while the primary is down.
set -eu

PGDATA="${PGDATA:-/var/lib/postgresql/data}"
PRIMARY_HOST="${PRIMARY_HOST:-warehouse-primary}"
SLOT="${REPLICATION_SLOT:-replica_1}"

if [ ! -s "$PGDATA/PG_VERSION" ]; then
  echo "replica: no data directory yet - cloning from ${PRIMARY_HOST}"
  mkdir -p "$PGDATA"
  chown -R postgres:postgres "$PGDATA"
  chmod 700 "$PGDATA"

  until su-exec postgres pg_isready -q -h "$PRIMARY_HOST" -p 5432; do
    echo "replica: waiting for primary..."
    sleep 2
  done

  # Copy the primary database into the empty data folder.
  clone() {
    rm -rf "${PGDATA:?}"/*
    su-exec postgres env PGPASSWORD="$REPLICATION_PASSWORD" \
      pg_basebackup -h "$PRIMARY_HOST" -p 5432 -U "$REPLICATION_USER" \
      -D "$PGDATA" -X stream -R -S "$SLOT" "$@"
  }
  # The first copy creates a "slot" on the primary (it keeps the changes the replica still needs).
  # If the slot already exists, copy again without creating it.
  clone -C || clone
  echo "replica: clone complete"
fi

exec docker-entrypoint.sh postgres \
  -c hot_standby=on \
  -c hot_standby_feedback=on \
  -c max_connections=100
