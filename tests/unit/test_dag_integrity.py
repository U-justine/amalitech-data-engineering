"""The DAG files import without errors and are wired correctly.
Skipped when Airflow isn't installed (CI also checks inside the Airflow image)."""

from pathlib import Path

import pytest

pytest.importorskip("airflow")

from airflow.models import DagBag  # noqa: E402

DAGS = Path(__file__).resolve().parents[2] / "dags"


# Load all the DAG files once.
@pytest.fixture(scope="module")
def dagbag():
    return DagBag(dag_folder=str(DAGS), include_examples=False)


# All 4 DAGs load without errors.
def test_all_dags_load(dagbag):
    assert dagbag.import_errors == {}
    assert set(dagbag.dag_ids) == {"sales_ingest", "sales_load", "platform_health", "daily_report"}


# sales_ingest does not use the database, so it works when the database is down.
def test_ingest_never_uses_the_database(dagbag):
    imports = [
        line for line in (DAGS / "sales_ingest_dag.py").read_text().splitlines() if "import" in line
    ]
    assert not any("database" in line for line in imports)
    assert dagbag.dags["sales_ingest"].get_task("move_watermark").outlets


# sales_load retries with growing waits and sends an email on failure.
def test_load_retries_with_growing_waits(dagbag):
    dag = dagbag.dags["sales_load"]
    task = dag.get_task("prepare_database")
    assert task.retries >= 3 and task.retry_exponential_backoff
    assert task.on_failure_callback is not None  # email alert
    assert dag.get_task("quality_checks").upstream_task_ids == {"update_daily_totals"}


# The health check runs every 2 minutes and the report every morning.
def test_schedules(dagbag):
    assert dagbag.dags["platform_health"].schedule_interval == "*/2 * * * *"
    assert dagbag.dags["daily_report"].schedule_interval == "0 6 * * *"
