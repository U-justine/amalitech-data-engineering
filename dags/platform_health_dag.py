# Checks the health of the whole platform every 2 minutes.

import logging
from datetime import datetime, timedelta, timezone

from airflow.decorators import dag, task
from airflow.exceptions import AirflowFailException

from common import alerts, config, database, health, health_database, health_minio, loading, storage

log = logging.getLogger(__name__)


# Run every check. Returns all the results and True if the primary database is up.
def run_all_checks():
    results = health_minio.check_minio()
    database_results, primary_up = health_database.check_database_up()
    results += database_results
    if primary_up:
        results += health_database.check_database_inside()
    return results, primary_up


# Save the results: always in MinIO, and in the database when it is up.
def save_results(results, status, checked_at, primary_up):
    snapshot = {"checked_at": checked_at.isoformat(), "status": status, "checks": results}
    storage.write_json(config.HEALTH_FILE, snapshot)
    if primary_up:
        with database.opened("write", attempts=1) as conn:
            loading.save_health(conn, results, checked_at)


# Send ONE email with the checks that went wrong and the checks that are fine again.
def send_alerts(results):
    open_alerts = alerts.open_alerts("health:")
    problems, fixed = [], []
    for r in results:
        key = f"health:{r['name']}"
        if r["status"] != health.OK and alerts.is_due(key, r["status"]):
            problems.append(r)
        elif r["status"] == health.OK and key in open_alerts:
            fixed.append(r)
    alerts.send_health_summary(problems, fixed)


@dag(
    dag_id="platform_health",
    schedule="*/2 * * * *",  # every 2 minutes
    start_date=datetime(2024, 1, 1),
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 0, "execution_timeout": timedelta(seconds=110)},
    tags=["monitoring"],
)
def platform_health():
    # Run all the checks, save the results, send the alerts.
    @task
    def check_everything():
        checked_at = datetime.now(timezone.utc)
        results, primary_up = run_all_checks()
        status = health.overall(results)

        for r in results:
            log.info("%-30s %-8s %s", r["name"], r["status"].upper(), r["message"])

        save_results(results, status, checked_at, primary_up)
        send_alerts(results)

        if status == health.CRITICAL:
            critical = [r["message"] for r in results if r["status"] == health.CRITICAL]
            raise AirflowFailException("; ".join(critical))
        return status

    check_everything()


platform_health()
