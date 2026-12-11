"""End-to-end data-flow test against a running stack:

    MinIO (ingestion) -> Airflow (processing) -> PostgreSQL primary (write)
                      -> PostgreSQL replica (read) -> Metabase (API)

Run with the platform up:   RUN_INTEGRATION=1 pytest tests/integration -v -m "not outage"
Tests are ordered and share state through module-level variables.
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone
from decimal import Decimal

import psycopg2
import pytest
import requests

import generate_sales as gen
from tests.integration.helpers import (
    BUCKET,
    METABASE_URL,
    PROCESSED,
    RAW,
    STAGING,
    Airflow,
    keys,
    primary,
    read_json,
    replica_as_analyst,
    requires_stack,
    s3_client,
    scalar,
    wait_for,
)

pytestmark = requires_stack

TAG = uuid.uuid4().hex[:8]
FILES = {f"e2e_{TAG}_{i}.csv": 200 for i in range(2)}
FILE_KEYS = [f"{RAW}{n}" for n in FILES]
STARTED = datetime.now().astimezone()


# A MinIO connection shared by all the tests in this file.
@pytest.fixture(scope="module")
def s3():
    return s3_client()


# An Airflow connection shared by all the tests, with every DAG switched on.
@pytest.fixture(scope="module")
def af():
    a = Airflow()
    a.unpause_all()
    return a


# A connection to the primary database shared by all the tests.
@pytest.fixture(scope="module")
def pg():
    conn = primary()
    yield conn
    conn.close()


# Have all these files been saved in the file log with this status?
def loaded(pg, file_keys, status="loaded") -> bool:
    try:
        n = scalar(
            pg,
            "SELECT COUNT(*) FROM analytics.etl_file_log WHERE file_key = ANY(%s) AND status = %s",
            (list(file_keys), status),
        )
    except psycopg2.errors.UndefinedTable:
        return False
    return n == len(file_keys)


# Read all the watermarks, but only once the daily totals watermark has moved past the start.
# Gives back None (not ready yet) so wait_for keeps trying.
def daily_totals_done(pg):
    with pg.cursor() as cur:
        cur.execute("SELECT name, value FROM analytics.etl_watermark")
        wms = dict(cur.fetchall())
    if wms.get("agg_daily_sales") and wms["agg_daily_sales"] >= STARTED:
        return wms
    return None


# Ingestion
def test_01_upload_raw_files(s3):
    try:
        s3.head_bucket(Bucket=BUCKET)
    except Exception:
        s3.create_bucket(Bucket=BUCKET)
    for i, (name, rows) in enumerate(FILES.items()):
        body = gen.to_csv(gen.generate_rows(rows, seed=1000 + i, dirty_rate=0.08, days_back=1))
        s3.put_object(Bucket=BUCKET, Key=f"{RAW}{name}", Body=body)


# Processing
def test_02_airflow_ingests_and_loads(af, pg):
    af.trigger("sales_ingest")  # sales_load is triggered by the outbox dataset (and every 5 min)
    wait_for(lambda: loaded(pg, FILE_KEYS), "both e2e files to be loaded into the warehouse")


# Check that the files moved from incoming/ to processed/, and the batches to staging/loaded/.
def test_03_files_moved_through_the_buckets(s3):
    for name in FILES:
        assert f"{RAW}{name}" not in keys(s3, RAW)
        assert any(k.endswith(f"/{name}") for k in keys(s3, PROCESSED))
    loaded_batches = [k for k in keys(s3, f"{STAGING}loaded/") if TAG in k]
    assert len(loaded_batches) == 2 * len(FILES)  # .csv.gz + .json per batch
    assert not [k for k in keys(s3, f"{STAGING}outbox/") if TAG in k]


# Storage (write)
def test_04_primary_contains_clean_data(pg):
    with pg.cursor() as cur:
        cur.execute(
            """SELECT SUM(rows_read), SUM(rows_loaded), SUM(rows_rejected), SUM(duplicates)
               FROM analytics.etl_file_log WHERE file_key = ANY(%s)""",
            (FILE_KEYS,),
        )
        read, ld, rejected, dups = cur.fetchone()
        assert ld > 0 and read == ld + rejected + dups
        assert (
            scalar(
                pg,
                "SELECT COUNT(*) FROM analytics.fact_sales WHERE source_file = ANY(%s)",
                (FILE_KEYS,),
            )
            == ld
        )
        bad = scalar(
            pg,
            """SELECT COUNT(*) FROM analytics.fact_sales WHERE source_file = ANY(%s)
               AND (quantity <= 0 OR customer_id IS NULL OR net_amount > gross_amount
                    OR country IN ('usa', 'US', 'UK', 'Deutschland')
                    OR category <> TRIM(category))""",
            (FILE_KEYS,),
        )
        assert bad == 0


# Storage (read)
def test_05_replica_serves_reads_and_rejects_writes(pg):
    expected = scalar(pg, "SELECT COUNT(*) FROM analytics.fact_sales")
    ro = replica_as_analyst()
    try:
        wait_for(
            lambda: scalar(ro, "SELECT COUNT(*) FROM analytics.fact_sales") == expected,
            "replica to catch up",
            60,
        )
        assert scalar(ro, "SELECT pg_is_in_recovery()") is True
        with pytest.raises(psycopg2.Error):
            scalar(ro, "INSERT INTO analytics.etl_watermark (name) VALUES ('nope') RETURNING 1")
    finally:
        ro.close()


# Watermarks
def test_06_watermarks_advance(s3, pg):
    state = read_json(s3, "_state/ingest_watermark.json")
    assert datetime.fromisoformat(state["watermark"]) >= STARTED.replace(microsecond=0)
    # The daily totals are made by the step after loading, so on a slow machine they
    # may not be ready yet. Wait for them instead of checking only once.
    wms = wait_for(lambda: daily_totals_done(pg), "the daily totals watermark to move")
    assert {"sales_event_time", "agg_daily_sales"} <= wms.keys()
    # incremental aggregate stays exactly in sync with the facts
    assert scalar(
        pg,
        """SELECT (SELECT SUM(revenue) FROM analytics.agg_daily_sales)
                = (SELECT SUM(net_amount) FROM analytics.fact_sales WHERE status = 'Completed')""",
    )


# Send the same orders again and check that no duplicate rows appear.
def test_07_resending_orders_is_idempotent(af, s3, pg):
    name = f"e2e_{TAG}_resend.csv"
    body = gen.to_csv(
        gen.generate_rows(200, seed=1000, dirty_rate=0.08, days_back=1)
    )  # same orders as file 0
    before = scalar(pg, "SELECT COUNT(*) FROM analytics.fact_sales")
    s3.put_object(Bucket=BUCKET, Key=f"{RAW}{name}", Body=body)
    af.trigger("sales_ingest")
    wait_for(lambda: loaded(pg, [f"{RAW}{name}"]), "re-sent file to load")
    assert scalar(pg, "SELECT COUNT(*) FROM analytics.fact_sales") == before
    assert scalar(pg, "SELECT COUNT(*) - COUNT(DISTINCT order_id) FROM analytics.fact_sales") == 0


# Anomalies
def test_08_critical_anomaly_is_quarantined_and_alerted(af, s3, pg):
    name = f"e2e_{TAG}_bad.csv"
    s3.put_object(
        Bucket=BUCKET,
        Key=f"{RAW}{name}",
        Body=gen.to_csv(gen.generate_rows(200, seed=7, dirty_rate=0.08, anomaly="bad_batch")),
    )
    af.trigger("sales_ingest")
    wait_for(
        lambda: loaded(pg, [f"{RAW}{name}"], status="quarantined"), "bad batch to be quarantined"
    )
    assert (
        scalar(
            pg,
            "SELECT COUNT(*) FROM analytics.fact_sales WHERE source_file = %s",
            (f"{RAW}{name}",),
        )
        == 0
    )
    assert (
        scalar(
            pg,
            """SELECT severity FROM analytics.data_anomalies
               WHERE file_key = %s AND check_name = 'reject_rate'""",
            (f"{RAW}{name}",),
        )
        == "critical"
    )
    assert any(TAG in k and "bad" in k for k in keys(s3, f"{STAGING}quarantine/"))
    alerts = [
        read_json(s3, k)
        for k in keys(s3, f"monitoring/alerts/{datetime.now(timezone.utc):%Y-%m-%d}/")
    ]
    assert any(
        name in a["text"] and a["level"] == "critical" and "quarantined" in a["text"]
        for a in alerts
    )


# Health
def test_09_health_monitor_reports(af, s3):
    af.trigger("platform_health")

    # Return the health results if they are newer than the start of the tests.
    def fresh():
        snap = read_json(s3, "monitoring/health/latest.json")
        return snap if datetime.fromisoformat(snap["checked_at"]) > STARTED else None

    snap = wait_for(fresh, "a fresh health snapshot", 300)
    checks = {c["name"]: c for c in snap["checks"]}
    assert checks["warehouse_primary"]["status"] == "ok"
    assert checks["warehouse_replica"]["status"] == "ok"
    assert checks["minio"]["status"] == "ok"
    assert "replication_lag_mb" in checks and "data_freshness_pct" in checks


# Metabase
def test_10_metabase_healthy():
    assert requests.get(f"{METABASE_URL}/api/health", timeout=10).json()["status"] == "ok"


# Log in to Metabase (shared by the Metabase tests).
@pytest.fixture(scope="module")
def metabase():
    s = requests.Session()
    r = s.post(
        f"{METABASE_URL}/api/session",
        json={
            "username": os.environ["METABASE_ADMIN_EMAIL"],
            "password": os.environ["METABASE_ADMIN_PASSWORD"],
        },
        timeout=30,
    )
    assert r.status_code == 200, f"Metabase login failed – run metabase-setup first: {r.text}"
    s.headers["X-Metabase-Session"] = r.json()["id"]
    return s


# Find a dashboard by its name and return it.
def _dashboard(metabase, name):
    found = [
        d
        for d in metabase.get(f"{METABASE_URL}/api/dashboard/", timeout=30).json()
        if d["name"] == name
    ]
    assert found, f"{name} dashboard not found"
    return metabase.get(f"{METABASE_URL}/api/dashboard/{found[0]['id']}", timeout=30).json()


# Metabase sales dashboard matches replica.
@pytest.mark.metabase
def test_11_metabase_sales_dashboard_matches_replica(metabase):
    dash = _dashboard(metabase, "Sales Performance")
    assert len(dash["dashcards"]) >= 10
    card = next(dc["card"] for dc in dash["dashcards"] if dc["card"]["name"] == "Total Revenue")
    res = metabase.post(f"{METABASE_URL}/api/card/{card['id']}/query", timeout=120).json()
    assert res["status"] == "completed", res
    ro = replica_as_analyst()
    try:
        expected = scalar(ro, "SELECT total_revenue FROM analytics.v_kpis")
    finally:
        ro.close()
    assert abs(Decimal(str(res["data"]["rows"][0][0])) - expected) < Decimal("0.01")


# Metabase health dashboard.
@pytest.mark.metabase
def test_12_metabase_health_dashboard(metabase):
    dash = _dashboard(metabase, "Platform Health")
    for dc in dash["dashcards"]:
        res = metabase.post(f"{METABASE_URL}/api/card/{dc['card']['id']}/query", timeout=120).json()
        assert res["status"] == "completed", (dc["card"]["name"], res.get("error"))
