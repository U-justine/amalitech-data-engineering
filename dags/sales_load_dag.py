# Step 2 of the pipeline: move the cleaned batches from the outbox into the database.

import logging
from datetime import datetime, timedelta

from airflow.datasets import Dataset
from airflow.decorators import dag, task
from airflow.exceptions import AirflowFailException
from airflow.operators.python import get_current_context
from airflow.timetables.datasets import DatasetOrTimeSchedule
from airflow.timetables.trigger import CronTriggerTimetable

from common import alerts, checks, config, database, loading, storage, watermarks

log = logging.getLogger(__name__)

# sales_ingest updates this dataset when it adds batches
OUTBOX = Dataset("s3://raw-data/staging/outbox")

# Quality rules checked after every load. Each query must return true.
QUALITY_RULES = {
    "no negative amounts": "SELECT COUNT(*) = 0 FROM analytics.fact_sales WHERE net_amount < 0",
    "net <= gross": "SELECT COUNT(*) = 0 FROM analytics.fact_sales WHERE net_amount > gross_amount",
    "no future orders": (
        "SELECT COUNT(*) = 0 FROM analytics.fact_sales WHERE order_date > CURRENT_DATE + 1"
    ),
    "daily totals match": """
        SELECT COALESCE((SELECT SUM(revenue) FROM analytics.agg_daily_sales), 0)
             = COALESCE((SELECT SUM(net_amount) FROM analytics.fact_sales
                         WHERE status = 'Completed'), 0)
    """,
}


# Mark which orders are late (older than the event-time watermark).
def mark_late_orders(conn, clean, is_backfill):
    if is_backfill or clean.empty:
        clean["is_late"] = False
        return
    with conn.cursor() as cur:
        event_watermark = watermarks.read_from_db(cur, watermarks.EVENT_TIME)
    conn.rollback()  # we only read, so close the transaction
    clean["is_late"] = watermarks.late_flags(clean["order_ts"], event_watermark)


# Run the data checks on a batch and decide: "loaded" or "quarantined".
def check_and_decide(clean, info, history):
    problems = checks.check_batch(clean, info, history, info.get("backfill", False))
    if info.get("file_error"):
        problems.append(checks.problem("file_rejected", checks.CRITICAL, info["file_error"][:300]))

    has_critical = checks.worst(problems) == checks.CRITICAL
    if info.get("file_error") or (config.QUARANTINE_CRITICAL and has_critical):
        return problems, "quarantined"
    return problems, "loaded"


# Send an email saying that a batch was quarantined, with the reasons.
def alert_quarantine(info, name, problems):
    reasons = "\n".join(p["message"] for p in problems if p["severity"] == checks.CRITICAL)
    where = f"{config.QUARANTINE}{storage.today()}/{name}"
    alerts.send_alert(
        f"quarantine:{info['source_file']}",
        "critical",
        f"Bad data quarantined: {info['source_file']} was NOT loaded",
        f"{reasons}\nBatch kept in MinIO: {where}",
    )


@dag(
    dag_id="sales_load",
    # Run when the outbox changes, and also every 5 minutes
    schedule=DatasetOrTimeSchedule(
        timetable=CronTriggerTimetable("*/5 * * * *", timezone="UTC"), datasets=[OUTBOX]
    ),
    start_date=datetime(2024, 1, 1),
    catchup=False,
    max_active_runs=1,
    default_args={
        "retries": 4,
        "retry_delay": timedelta(seconds=30),
        "retry_exponential_backoff": True,  # wait 30s, 1m, 2m, 4m between tries
        "max_retry_delay": timedelta(minutes=5),
        "on_failure_callback": alerts.task_failed,
    },
    tags=["sales"],
)
def sales_load():
    # Check that the database answers, and create the tables if needed.
    @task
    def prepare_database():
        with database.opened("write", attempts=5) as conn:
            database.create_tables(conn)

    # Load every waiting batch, oldest first. Each batch is saved in one transaction.
    @task(execution_timeout=timedelta(minutes=30))
    def load_batches():
        names = storage.waiting_batches()
        if not names:
            return "outbox empty"

        # What "normal" looks like (read from the replica)
        with database.opened("read") as reader:
            history = database.load_history(reader)

        run_id = get_current_context()["run_id"]
        summary = {"loaded": 0, "quarantined": 0, "skipped": 0}
        with database.opened("write") as conn:
            for name in names:
                clean, info = storage.open_batch(name)

                # Already loaded before? Then just tidy up the outbox.
                if database.already_loaded(conn, info["source_file"], info["etag"]):
                    storage.archive_batch(name, config.LOADED)
                    summary["skipped"] += 1
                    continue

                mark_late_orders(conn, clean, info.get("backfill", False))
                problems, status = check_and_decide(clean, info, history)

                loading.save_batch(conn, clean, info, problems, status, run_id)
                if status == "quarantined":
                    storage.archive_batch(name, config.QUARANTINE)
                    alert_quarantine(info, name, problems)
                else:
                    storage.archive_batch(name, config.LOADED)
                summary[status] += 1
                log.info(
                    "%s -> %s %s", name, status, [f"{p['check']}:{p['severity']}" for p in problems]
                )
        log.info("Summary: %s", summary)
        return summary

    # Update the daily totals table, only for the days that got new rows.
    @task
    def update_daily_totals():
        with database.opened("write") as conn:
            days = loading.refresh_daily_totals(conn)
        log.info("Updated %d day(s) of daily totals", days)

    # Check that the numbers in the database make sense. Fails the run if not.
    @task
    def quality_checks():
        with database.opened("write") as conn:
            failed = [
                name for name, sql in QUALITY_RULES.items() if not database.query(conn, sql)[0][0]
            ]
        if failed:
            raise AirflowFailException(f"Quality checks failed: {failed}")

    # The order of the steps
    prepare_database() >> load_batches() >> update_daily_totals() >> quality_checks()


sales_load()
