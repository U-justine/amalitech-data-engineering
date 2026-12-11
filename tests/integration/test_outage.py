"""Chaos test: the warehouse primary goes offline in the middle of the data flow.

Expected behaviour:
  * ingestion keeps working – new data is cleaned and buffered in the MinIO outbox
  * the health monitor flags the primary as CRITICAL and reports the backlog
  * dashboards keep reading from the replica
  * when the primary is back, the backlog drains with no loss and no duplicates

Needs the docker compose stack (it stops/starts a container):
    RUN_INTEGRATION=1 pytest tests/integration -v -m outage
"""

from __future__ import annotations

import uuid
from datetime import datetime

import pytest

import generate_sales as gen
from tests.integration.helpers import (
    BUCKET,
    RAW,
    STAGING,
    Airflow,
    compose,
    keys,
    primary,
    read_json,
    replica_as_analyst,
    requires_stack,
    s3_client,
    scalar,
    wait_for,
)

pytestmark = [requires_stack, pytest.mark.outage]

TAG = uuid.uuid4().hex[:8]
NAME = f"outage_{TAG}.csv"


# Stop the database and check that new data is kept safe and the outage is seen.
def test_outage_buffers_then_recovers():
    s3, af = s3_client(), Airflow()
    af.unpause_all()
    with primary() as conn:
        facts_before = scalar(conn, "SELECT COUNT(*) FROM analytics.fact_sales")

    compose("stop", "warehouse-primary")
    try:
        started = datetime.now().astimezone()
        s3.put_object(
            Bucket=BUCKET,
            Key=f"{RAW}{NAME}",
            Body=gen.to_csv(gen.generate_rows(150, seed=None, dirty_rate=0.05)),
        )
        af.trigger("sales_ingest")

        # 1. ingestion still works: the batch is cleaned and buffered in the outbox
        wait_for(
            lambda: any(TAG in k for k in keys(s3, f"{STAGING}outbox/")),
            "batch to be buffered in the outbox",
        )
        assert f"{RAW}{NAME}" not in keys(s3, RAW)

        # 2. the health monitor sees the outage and the backlog
        af.trigger("platform_health")

        # Helper: outage snapshot.
        def outage_snapshot():
            snap = read_json(s3, "monitoring/health/latest.json")
            if datetime.fromisoformat(snap["checked_at"]) <= started:
                return None
            checks = {c["name"]: c for c in snap["checks"]}
            primary_down = checks["warehouse_primary"]["status"] == "critical"
            batch_waiting = checks["outbox_backlog_min"]["details"]["batches"] >= 1
            return checks if primary_down and batch_waiting else None

        # A health check that started before the file was cleaned would not see it yet,
        # so we wait for a result that shows BOTH the outage and the waiting batch.
        af.trigger("platform_health")
        wait_for(outage_snapshot, "health monitor to see the outage and the waiting batch", 300)

        # 3. reads keep working on the replica
        ro = replica_as_analyst()
        try:
            assert scalar(ro, "SELECT COUNT(*) FROM analytics.fact_sales") >= facts_before
        finally:
            ro.close()
    finally:
        compose("start", "warehouse-primary")

    # 4. recovery: the backlog drains (retries / next scheduled run), nothing lost or duplicated
    af.trigger("sales_load")

    # Has the waiting file been loaded into the database?
    def drained():
        with primary() as conn:
            return scalar(
                conn,
                "SELECT COUNT(*) FROM analytics.etl_file_log "
                "WHERE file_key = %s AND status = 'loaded'",
                (f"{RAW}{NAME}",),
            )

    wait_for(drained, "buffered batch to load after the primary came back")
    assert not [k for k in keys(s3, f"{STAGING}outbox/") if TAG in k]
    with primary() as conn:
        assert scalar(conn, "SELECT COUNT(*) FROM analytics.fact_sales") > facts_before
        assert (
            scalar(conn, "SELECT COUNT(*) - COUNT(DISTINCT order_id) FROM analytics.fact_sales")
            == 0
        )
