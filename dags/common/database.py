# Everything that talks to the PostgreSQL database.

import logging
import random
import time
from contextlib import contextmanager
from pathlib import Path

import psycopg2

from common import config

log = logging.getLogger(__name__)
SCHEMA_FILE = Path(__file__).resolve().parent.parent / "sql" / "warehouse_schema.sql"


# Raised when the database cannot be reached after all the retries.
class DatabaseDown(RuntimeError):
    pass


# The settings needed to connect. role is "write" (primary) or "read" (replica).
def connection_settings(role):
    if role == "write":
        host, port = config.PRIMARY_HOST, config.PRIMARY_PORT
    else:
        host, port = config.REPLICA_HOST, config.REPLICA_PORT
    return {
        "host": host,
        "port": port,
        "dbname": config.DB_NAME,
        "user": config.DB_USER,
        "password": config.DB_PASSWORD,
        "connect_timeout": 5,  # give up after 5 seconds instead of waiting forever
        # stop any query that runs longer than 5 minutes
        "options": "-c statement_timeout=300000 -c TimeZone=UTC",
        "application_name": "mini-data-platform",
    }


# Open a connection, trying again with longer waits if the database does not answer.
def connect(role="write", attempts=4):
    for attempt in range(1, attempts + 1):
        try:
            return psycopg2.connect(**connection_settings(role))
        except psycopg2.OperationalError as error:
            if attempt == attempts:
                raise DatabaseDown(
                    f"{role} database unreachable after {attempts} tries: {error}"
                ) from error
            wait = random.uniform(0, min(20, 2 ** (attempt - 1)))
            log.warning(
                "Database not reachable (try %d/%d), waiting %.1fs: %s",
                attempt,
                attempts,
                wait,
                error,
            )
            time.sleep(wait)


# Open a connection for reading: use the replica, or the primary if the replica is down.
def connect_for_reading():
    try:
        return connect("read", attempts=2)
    except DatabaseDown:
        log.warning("Replica is down - reading from the primary instead")
        return connect("write")


# Use with "with": opens a connection and always closes it at the end.
# role "write" = primary, "read" = replica (or the primary if the replica is down).
@contextmanager
def opened(role="write", attempts=4):
    conn = connect_for_reading() if role == "read" else connect(role, attempts)
    try:
        yield conn
    finally:
        conn.close()


# Quick test: is the database up? Returns (is_up, milliseconds, error message).
def ping(role):
    start = time.monotonic()
    try:
        settings = connection_settings(role)
        settings["connect_timeout"] = 3
        psycopg2.connect(**settings).close()
        milliseconds = round((time.monotonic() - start) * 1000, 1)
        return True, milliseconds, None
    except psycopg2.Error as error:
        first_line = str(error).strip().splitlines()[0]
        return False, None, first_line


# Run a SELECT query and return all the rows.
def query(conn, sql, params=None):
    with conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall()


# Create the tables and views if they do not exist yet.
def create_tables(conn):
    with conn, conn.cursor() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(7310001)")
        cur.execute(SCHEMA_FILE.read_text())


# Has this exact file (same name and same content) already been loaded?
def already_loaded(conn, file_key, etag):
    sql = """
        SELECT 1 FROM analytics.etl_file_log
        WHERE file_key = %s AND etag = %s AND status = 'loaded'
    """
    return len(query(conn, sql, (file_key, etag))) > 0


# Read what "normal" looks like, for the data checks:
def load_history(conn):
    file_sizes = query(
        conn,
        """
        SELECT rows_read FROM analytics.etl_file_log
        WHERE status = 'loaded' AND file_key NOT LIKE '%%backfill/%%'
        ORDER BY processed_at DESC LIMIT 20
    """,
    )
    usual_prices = query(
        conn,
        """
        SELECT product_id, percentile_cont(0.5) WITHIN GROUP (ORDER BY unit_price)::float
        FROM analytics.fact_sales
        WHERE loaded_at > now() - interval '30 days'
        GROUP BY product_id
    """,
    )
    categories = query(conn, "SELECT DISTINCT category FROM analytics.fact_sales")
    countries = query(conn, "SELECT DISTINCT country FROM analytics.fact_sales")
    return {
        "file_sizes": [row[0] for row in file_sizes],
        "usual_prices": dict(usual_prices),
        "categories": [row[0] for row in categories],
        "countries": [row[0] for row in countries],
    }
