# Step 1 of the pipeline: find new raw files in MinIO, clean them, put them in the outbox.

import io
import logging
from datetime import datetime, timedelta

import pandas as pd
from airflow.datasets import Dataset
from airflow.decorators import dag, task
from airflow.exceptions import AirflowFailException, AirflowSkipException
from airflow.sensors.base import PokeReturnValue
from airflow.utils.trigger_rule import TriggerRule

from common import alerts, cleaning, config, storage, watermarks

log = logging.getLogger(__name__)

# When this DAG updates the outbox, Airflow starts sales_load
OUTBOX = Dataset("s3://raw-data/staging/outbox")


# Make a unique batch name: upload time + file name + file fingerprint.
def batch_name(file, name):
    arrived = datetime.fromisoformat(file["modified"]).strftime("%Y%m%dT%H%M%S%f")
    short_name = name.replace("/", "_").removesuffix(".csv")
    return f"{arrived}__{short_name}__{file['etag'][:12]}"


# Save the bad rows of a file into the rejected/ folder, so people can see what was wrong.
def save_rejected_rows(rejected, name):
    buffer = io.StringIO()
    rejected.to_csv(buffer, index=False)
    key = f"{config.REJECTED}{storage.today()}/{name.removesuffix('.csv')}_rejected_rows.csv"
    storage.write(key, buffer.getvalue().encode())


@dag(
    dag_id="sales_ingest",
    schedule="*/5 * * * *",  # every 5 minutes
    start_date=datetime(2024, 1, 1),
    catchup=False,
    max_active_runs=1,
    default_args={
        "retries": 2,
        "retry_delay": timedelta(seconds=30),
        "on_failure_callback": alerts.task_failed,
    },
    tags=["sales"],
)
def sales_ingest():
    # Wait up to 3 minutes for CSV files newer than the watermark.
    @task.sensor(poke_interval=15, timeout=3 * 60, mode="reschedule", soft_fail=True)
    def find_new_files():
        storage.make_bucket()
        since = watermarks.scan_from(watermarks.ingest_watermark())
        new_files = []
        for file in storage.list_files(config.INCOMING):
            is_csv = file["key"].endswith(".csv")
            is_new = since is None or datetime.fromisoformat(file["modified"]) > since
            if is_csv and is_new:
                new_files.append(file)
        log.info("Found %d new file(s) since %s", len(new_files), since)
        return PokeReturnValue(is_done=len(new_files) > 0, xcom_value=new_files)

    # Clean ONE file and save the result in the outbox. Airflow runs this once per file.
    @task(max_active_tis_per_dag=4)
    def clean_file(file):
        key = file["key"]
        name = key[len(config.INCOMING) :]  # for example "sales_01.csv" or "backfill/sales_01.csv"
        batch = batch_name(file, name)
        info = {
            "batch": batch,
            "source_file": key,
            "etag": file["etag"],
            "arrived_at": file["modified"],
            "backfill": name.startswith("backfill/"),
        }

        try:
            raw = cleaning.read_csv(storage.read(key))
            clean, rejected, stats = cleaning.clean_sales(raw, key)
        except cleaning.BadFileError as error:
            # The whole file is unusable: move it to rejected/ and save an EMPTY batch.
            # The load step will then record the problem and send an alert.
            log.error("Bad file %s: %s", key, error)
            storage.move(key, f"{config.REJECTED}{storage.today()}/{name}")
            info.update(
                rows_read=0, rows_rejected=0, duplicates=0, extra_columns=[], file_error=str(error)
            )
            storage.save_batch(batch, pd.DataFrame(columns=cleaning.CLEAN_COLUMNS), info)
            return {"file": key, "modified": file["modified"], "result": "bad file"}

        info.update(stats)
        if len(rejected) > 0:
            save_rejected_rows(rejected, name)
        storage.save_batch(batch, clean, info)
        storage.move(key, f"{config.PROCESSED}{storage.today()}/{name}")
        log.info(
            "%s: %d clean, %d rejected, %d duplicates",
            key,
            len(clean),
            len(rejected),
            stats["duplicates"],
        )
        return {"file": key, "modified": file["modified"], "result": "cleaned"}

    # Move the ingest watermark forward, but never past a file that failed.
    @task(trigger_rule=TriggerRule.ALL_DONE, outlets=[OUTBOX])
    def move_watermark(files, results):
        # No new files this time (the sensor gave up): nothing to do
        if not files:
            raise AirflowSkipException("No new files")

        done = {r["file"] for r in (results or []) if r}
        ok_times = [f["modified"] for f in files if f["key"] in done]
        failed = [f for f in files if f["key"] not in done]

        old = watermarks.ingest_watermark()
        new = watermarks.next_ingest_watermark(old, ok_times, [f["modified"] for f in failed])
        watermarks.save_ingest_watermark(new, len(files))
        log.info("Ingest watermark: %s -> %s", old, new)

        if failed:
            names = [f["key"] for f in failed]
            raise AirflowFailException(f"{len(failed)} file(s) failed and will be retried: {names}")

    # The order of the steps
    files = find_new_files()
    results = clean_file.expand(file=files)
    move_watermark(files, results)


sales_ingest()
