# Watermarks: how the pipeline remembers how far it has got.

import json
from datetime import datetime, timedelta, timezone

import pandas as pd

from common import config, storage

# Names of the watermarks saved in the database
EVENT_TIME = "sales_event_time"
DAILY_TOTALS = "agg_daily_sales"


# Read the ingest watermark from MinIO. Returns None the very first time.
def ingest_watermark():
    state = storage.read_json(config.INGEST_WATERMARK_FILE, default={}) or {}
    return state.get("watermark")


# Save the new ingest watermark to MinIO.
def save_ingest_watermark(value, files_seen):
    state = {
        "watermark": value,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "files_seen": files_seen,
    }
    storage.write_json(config.INGEST_WATERMARK_FILE, state)


# The time from which to look for new files.
def scan_from(watermark):
    if not watermark:
        return None
    return datetime.fromisoformat(watermark) - timedelta(minutes=config.WATERMARK_OVERLAP_MINUTES)


# Work out the new ingest watermark after a run.
def next_ingest_watermark(old, ok_times, failed_times):
    new = max(ok_times, default=old)

    # Stop just before the oldest failed file, so it is tried again next time
    if failed_times:
        oldest_failure = datetime.fromisoformat(min(failed_times))
        just_before = (oldest_failure - timedelta(microseconds=1)).isoformat()
        if new:
            new = min(new, just_before)

    # Never go backwards
    if old and (new is None or new < old):
        new = old
    return new


# Remove the time zone from a date, so it can be compared with order times.
def as_plain_utc(moment):
    if moment is not None and moment.tzinfo is not None:
        moment = moment.astimezone(timezone.utc).replace(tzinfo=None)
    return moment


# For each order, True if it is older than the event-time watermark (a late arrival).
def late_flags(order_times, event_watermark):
    if event_watermark is None:
        return pd.Series(False, index=order_times.index)
    limit = pd.Timestamp(as_plain_utc(event_watermark))
    return pd.to_datetime(order_times) < limit


# Work out the new event-time watermark: newest order minus 48 hours.
def next_event_watermark(old, order_times):
    if len(order_times) == 0:
        return old
    newest_order = pd.to_datetime(order_times).max().to_pydatetime()
    new = newest_order - timedelta(hours=config.LATE_ARRIVAL_HOURS)
    old = as_plain_utc(old)
    if old is None:
        return new
    return max(old, new)


# Read a watermark from the database.
def read_from_db(cursor, name, lock=False):
    sql = "SELECT value FROM analytics.etl_watermark WHERE name = %s"
    if lock:
        sql += " FOR UPDATE"
    cursor.execute(sql, (name,))
    row = cursor.fetchone()
    if row:
        return row[0]
    return None


# Save a watermark in the database. GREATEST() makes sure it only moves forward.
def save_to_db(cursor, name, value, details=None):
    cursor.execute(
        """
        INSERT INTO analytics.etl_watermark (name, value, details, updated_at)
        VALUES (%s, %s, %s, now())
        ON CONFLICT (name) DO UPDATE SET
            value = GREATEST(analytics.etl_watermark.value, EXCLUDED.value),
            details = EXCLUDED.details,
            updated_at = now()
        """,
        (name, value, json.dumps(details or {}, default=str)),
    )
