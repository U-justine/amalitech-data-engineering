# Sends one email every morning with a summary of yesterday.

import logging
from datetime import datetime, timedelta, timezone

import pandas as pd
from airflow.decorators import dag, task

from common import alerts, checks, config, database, storage

log = logging.getLogger(__name__)


# Read yesterday's numbers from the database (from the replica when possible).
def read_numbers(day):
    with database.opened("read") as conn:
        files = database.query(
            conn,
            """
            SELECT COUNT(*) FILTER (WHERE status = 'loaded'),
                   COUNT(*) FILTER (WHERE status = 'quarantined'),
                   COALESCE(SUM(rows_loaded), 0),
                   COALESCE(SUM(rows_rejected), 0),
                   COALESCE(SUM(rows_late), 0)
            FROM analytics.etl_file_log
            WHERE processed_at::date = %s
        """,
            (day,),
        )[0]
        problems = dict(
            database.query(
                conn,
                """
            SELECT severity, COUNT(*) FROM analytics.data_anomalies
            WHERE detected_at::date = %s GROUP BY severity
        """,
                (day,),
            )
        )
        daily_rows = database.query(
            conn,
            """
            SELECT order_date, revenue FROM analytics.agg_daily_sales
            WHERE order_date BETWEEN %s - 14 AND %s ORDER BY order_date
        """,
            (day, day),
        )
    daily = pd.DataFrame(daily_rows, columns=["order_date", "revenue"])
    return files, problems, daily


# Build the summary email for one day (default: yesterday). Returns (subject, body).
def build_report(day=None):
    if day is None:
        day = (datetime.now(timezone.utc) - timedelta(days=1)).date()
    subject = f"Mini Data Platform: daily summary for {day:%d %B %Y}"
    lines = [f"Daily summary for {day:%A %d %B %Y}", ""]

    try:
        files, problems, daily = read_numbers(day)
    except database.DatabaseDown as error:
        lines.append("The database is unreachable, so there are no figures today.")
        lines.append(f"Error: {error}")
        files = None

    if files is not None:
        loaded, quarantined, rows, rejected, late = files
        revenue = 0
        if len(daily) > 0 and daily["order_date"].iloc[-1] == day:
            revenue = float(daily["revenue"].iloc[-1])
        usual = None
        if len(daily) > 1:
            usual = float(daily["revenue"].iloc[:-1].astype(float).median())

        lines.append(f"Files loaded:   {loaded}   (quarantined: {quarantined})")
        lines.append(f"Rows loaded:    {rows:,}   (rejected: {rejected:,}, late: {late:,})")
        revenue_line = f"Revenue:        {revenue:,.2f}"
        if usual:
            revenue_line += f"   (usual day: {usual:,.2f})"
        lines.append(revenue_line)
        lines.append(
            f"Data problems:  {problems.get('critical', 0)} critical, "
            f"{problems.get('warning', 0)} warning"
        )

        unusual_revenue = checks.revenue_check(daily)
        if unusual_revenue:
            lines.append(f"Warning: {unusual_revenue['message']}")

    # The latest health check result (saved in MinIO by platform_health)
    snapshot = storage.read_json(config.HEALTH_FILE, default={}) or {}
    lines.append("")
    lines.append(f"Platform health now: {snapshot.get('status', 'unknown').upper()}")
    not_ok = [c["message"] for c in snapshot.get("checks", []) if c["status"] != "ok"]
    for message in not_ok[:8]:  # show at most 8, to keep the email short
        lines.append(f"  - {message}")
    return subject, "\n".join(lines)


@dag(
    dag_id="daily_report",
    schedule="0 6 * * *",  # every day at 06:00 UTC
    start_date=datetime(2024, 1, 1),
    catchup=False,
    default_args={"retries": 2, "retry_delay": timedelta(minutes=5)},
    tags=["monitoring"],
)
def daily_report():
    # Build the summary and email it.
    @task
    def send_summary():
        subject, body = build_report()
        log.info("\n%s", body)
        alerts.send_message(subject, body, level="summary", key="daily_report")

    send_summary()


daily_report()
