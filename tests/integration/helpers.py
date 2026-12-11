"""Shared plumbing for the integration tests (talks to the running stack on localhost)."""

from __future__ import annotations

import json
import os
import subprocess
import time
import uuid
from pathlib import Path

import boto3
import psycopg2
import pytest
import requests
from botocore.client import Config

ROOT = Path(__file__).resolve().parents[2]
HOST = os.environ.get("PLATFORM_HOST", "localhost")
MINIO_URL = f"http://{HOST}:{os.environ.get('MINIO_API_HOST_PORT', '9000')}"
AIRFLOW_URL = f"http://{HOST}:{os.environ.get('AIRFLOW_HOST_PORT', '8080')}"
METABASE_URL = f"http://{HOST}:{os.environ.get('METABASE_HOST_PORT', '3000')}"
PRIMARY_PORT = int(os.environ.get("WAREHOUSE_PRIMARY_HOST_PORT", "5432"))
REPLICA_PORT = int(os.environ.get("WAREHOUSE_REPLICA_HOST_PORT", "5433"))
BUCKET = os.environ.get("MINIO_BUCKET", "raw-data")
RAW = os.environ.get("MINIO_RAW_PREFIX", "incoming/")
PROCESSED = os.environ.get("MINIO_PROCESSED_PREFIX", "processed/")
STAGING = os.environ.get("MINIO_STAGING_PREFIX", "staging/")
TIMEOUT = int(os.environ.get("E2E_TIMEOUT_SECONDS", "600"))
DAGS = ("sales_ingest", "sales_load", "platform_health")

requires_stack = pytest.mark.skipif(
    os.environ.get("RUN_INTEGRATION") != "1", reason="set RUN_INTEGRATION=1 with the stack running"
)


# Connect to MinIO from the test computer.
def s3_client():
    return boto3.client(
        "s3",
        endpoint_url=MINIO_URL,
        aws_access_key_id=os.environ["MINIO_ROOT_USER"],
        aws_secret_access_key=os.environ["MINIO_ROOT_PASSWORD"],
        region_name="us-east-1",
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )


# List the names of all files in a MinIO folder.
def keys(s3, prefix: str) -> list[str]:
    out = []
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=BUCKET, Prefix=prefix):
        out += [o["Key"] for o in page.get("Contents", [])]
    return out


# Read a JSON file from MinIO.
def read_json(s3, key: str):
    return json.loads(s3.get_object(Bucket=BUCKET, Key=key)["Body"].read())


# Connect to a PostgreSQL database with the given port, user and password.
def pg_connect(port: int, user: str, password: str):
    conn = psycopg2.connect(
        host=HOST,
        port=port,
        dbname=os.environ["WAREHOUSE_DB_NAME"],
        user=user,
        password=password,
        connect_timeout=5,
    )
    conn.autocommit = True
    return conn


# Connect to the primary database (the one we write to).
def primary():
    return pg_connect(
        PRIMARY_PORT, os.environ["WAREHOUSE_DB_USER"], os.environ["WAREHOUSE_DB_PASSWORD"]
    )


# Connect to the replica database as the read-only analyst user.
def replica_as_analyst():
    return pg_connect(
        REPLICA_PORT, os.environ["ANALYST_DB_USER"], os.environ["ANALYST_DB_PASSWORD"]
    )


# Run a query and return the first value of the first row.
def scalar(conn, sql: str, params=None):
    with conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchone()[0]


# Talks to Airflow through its web API.
class Airflow:
    # Log in to Airflow with the admin user.
    def __init__(self):
        self.s = requests.Session()
        self.s.auth = (os.environ["AIRFLOW_ADMIN_USER"], os.environ["AIRFLOW_ADMIN_PASSWORD"])

    # Switch on all the DAGs.
    def unpause_all(self):
        for dag in DAGS:
            r = self.s.patch(
                f"{AIRFLOW_URL}/api/v1/dags/{dag}",
                params={"update_mask": "is_paused"},
                json={"is_paused": False},
            )
            assert r.status_code == 200, r.text

    # Start a DAG now and return the id of the run.
    def trigger(self, dag: str) -> str:
        run_id = f"e2e__{uuid.uuid4().hex[:10]}"
        r = self.s.post(f"{AIRFLOW_URL}/api/v1/dags/{dag}/dagRuns", json={"dag_run_id": run_id})
        assert r.status_code == 200, r.text
        return run_id

    # Return the state of a run, for example 'running' or 'success'.
    def state(self, dag: str, run_id: str) -> str:
        return self.s.get(f"{AIRFLOW_URL}/api/v1/dags/{dag}/dagRuns/{run_id}").json()["state"]


# Try a check again and again until it is true, or fail the test after the timeout.
def wait_for(predicate, what: str, timeout: int = TIMEOUT, every: int = 5):
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        try:
            last = predicate()
        except Exception as exc:  # stack components may be restarting
            last = exc
            last_ok = False
        else:
            last_ok = bool(last)
        if last_ok:
            return last
        time.sleep(every)
    pytest.fail(f"Timed out after {timeout}s waiting for {what} (last: {last!r})")


# Run a docker compose command, for example 'stop warehouse-primary'.
def compose(*args: str) -> None:
    cmd = os.environ.get("COMPOSE_CMD", "docker compose").split() + list(args)
    subprocess.run(cmd, cwd=ROOT, check=True)  # noqa: S603 - fixed command from test config
