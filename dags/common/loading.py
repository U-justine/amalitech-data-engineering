# Saving data in the database: batches, daily totals and health results.

import json

import pandas as pd
from psycopg2.extras import execute_values

from common import watermarks
from common.cleaning import CLEAN_COLUMNS


# Turn a pandas table into a list of plain Python rows. Empty values become None.
def as_python_rows(table, columns):
    rows = []
    for row in table[columns].astype(object).itertuples(index=False):
        rows.append(tuple(None if pd.isna(value) else value for value in row))
    return rows


# The worst severity in a list of problems (None if there are none).
def worst_severity(problems):
    order = ["info", "warning", "critical"]
    return max((p["severity"] for p in problems), key=order.index, default=None)


# Save one batch in ONE transaction: the rows, the problems, the file log and the watermark.
def save_batch(conn, clean, info, problems, status, run_id):
    columns = CLEAN_COLUMNS + ["is_late"]
    with conn, conn.cursor() as cur:
        # 1. The rows (only if the batch is loaded, not quarantined)
        if status == "loaded" and len(clean) > 0:
            update_columns = ", ".join(f"{c} = EXCLUDED.{c}" for c in columns if c != "order_id")
            sql = (
                f"INSERT INTO analytics.fact_sales ({', '.join(columns)}) VALUES %s "
                f"ON CONFLICT (order_id) DO UPDATE SET {update_columns}, loaded_at = now()"
            )
            execute_values(cur, sql, as_python_rows(clean, columns))

            # Move the event-time watermark forward (not for old history files)
            if not info.get("backfill"):
                old = watermarks.read_from_db(cur, watermarks.EVENT_TIME, lock=True)
                new = watermarks.next_event_watermark(old, clean["order_ts"])
                watermarks.save_to_db(cur, watermarks.EVENT_TIME, new, {"batch": info["batch"]})

        # 2. The problems found by the data checks
        if problems:
            rows = []
            for p in problems:
                rows.append(("batch", info["source_file"], info["batch"], p["check"], p["severity"],
                             p["message"], status, run_id))  # fmt: skip
            sql = """
                INSERT INTO analytics.data_anomalies
                (source, file_key, batch_name, check_name, severity, message, action, dag_run_id)
                VALUES %s
            """
            execute_values(cur, sql, rows)

        # 3. One line in the file log
        rows_loaded = len(clean) if status == "loaded" else 0
        rows_late = int(clean["is_late"].sum()) if len(clean) > 0 else 0
        cur.execute(
            """
            INSERT INTO analytics.etl_file_log
                (file_key, etag, rows_read, rows_loaded, rows_rejected, duplicates, rows_late,
                 status, batch_name, arrived_at, max_severity, dag_run_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (file_key) DO UPDATE SET
                etag = EXCLUDED.etag, rows_read = EXCLUDED.rows_read,
                rows_loaded = EXCLUDED.rows_loaded, rows_rejected = EXCLUDED.rows_rejected,
                duplicates = EXCLUDED.duplicates, rows_late = EXCLUDED.rows_late,
                status = EXCLUDED.status, batch_name = EXCLUDED.batch_name,
                arrived_at = EXCLUDED.arrived_at, max_severity = EXCLUDED.max_severity,
                dag_run_id = EXCLUDED.dag_run_id, processed_at = now()
            """,
            (
                info["source_file"], info["etag"], info["rows_read"], rows_loaded,
                info["rows_rejected"], info["duplicates"], rows_late,
                status, info["batch"], info["arrived_at"], worst_severity(problems), run_id,
            ),
        )  # fmt: skip


# Update the daily totals table (agg_daily_sales), but ONLY for days that got new rows.
def refresh_daily_totals(conn):
    with conn, conn.cursor() as cur:
        # 1. Which days got new rows since last time?
        last_time = watermarks.read_from_db(cur, watermarks.DAILY_TOTALS, lock=True)
        if last_time:
            cur.execute(
                "SELECT DISTINCT order_date FROM analytics.fact_sales "
                "WHERE loaded_at > %s - interval '5 minutes'",
                (last_time,),
            )
        else:
            cur.execute("SELECT DISTINCT order_date FROM analytics.fact_sales")
        days = [row[0] for row in cur.fetchall()]
        if not days:
            return 0

        # 2. Recalculate the totals for those days
        cur.execute(
            """
            INSERT INTO analytics.agg_daily_sales
                (order_date, orders, revenue, units, customers,
                 cancelled_or_refunded, late_orders, updated_at)
            SELECT order_date,
                   COUNT(*) FILTER (WHERE status = 'Completed'),
                   COALESCE(SUM(net_amount) FILTER (WHERE status = 'Completed'), 0),
                   COALESCE(SUM(quantity) FILTER (WHERE status = 'Completed'), 0),
                   COUNT(DISTINCT customer_id),
                   COUNT(*) FILTER (WHERE status IN ('Cancelled', 'Refunded')),
                   COUNT(*) FILTER (WHERE is_late),
                   now()
            FROM analytics.fact_sales
            WHERE order_date = ANY(%s)
            GROUP BY order_date
            ON CONFLICT (order_date) DO UPDATE SET
                orders = EXCLUDED.orders, revenue = EXCLUDED.revenue, units = EXCLUDED.units,
                customers = EXCLUDED.customers,
                cancelled_or_refunded = EXCLUDED.cancelled_or_refunded,
                late_orders = EXCLUDED.late_orders, updated_at = now()
            """,
            (days,),
        )

        # 3. Remember how far we got
        cur.execute("SELECT MAX(loaded_at) FROM analytics.fact_sales")
        newest = cur.fetchone()[0]
        watermarks.save_to_db(cur, watermarks.DAILY_TOTALS, newest, {"days_refreshed": len(days)})
    return len(days)


# Save the health check results, and delete results older than 30 days.
def save_health(conn, results, checked_at):
    rows = []
    for r in results:
        rows.append(
            (
                checked_at,
                r["name"],
                r["status"],
                r.get("value"),
                r["message"],
                json.dumps(r.get("details", {})),
            )
        )
    with conn, conn.cursor() as cur:
        sql = """
            INSERT INTO analytics.platform_health
                (checked_at, check_name, status, value, message, details)
            VALUES %s
        """
        execute_values(cur, sql, rows)
        cur.execute(
            "DELETE FROM analytics.platform_health WHERE checked_at < now() - interval '30 days'"
        )
