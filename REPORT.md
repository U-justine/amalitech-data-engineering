# Mini Data Platform: Project Report

10 December 2026

## 1. Summary

The Mini Data Platform runs a complete sales data pipeline in Docker. Raw CSV files land in MinIO,
Airflow cleans and checks them, PostgreSQL stores them, and Metabase shows them on two dashboards.

A clean run on 10 December 2026 loaded **4,221 sales rows** from **5 files**, held back **287 invalid
rows**, and quarantined a deliberately bad file before it reached the database.

| Part | Tool | Address | Main files |
|---|---|---|---|
| File storage | MinIO (Silo build) | http://localhost:9001 | [storage.py](dags/common/storage.py) |
| Pipeline | Apache Airflow 2.10 | http://localhost:8080 | [dags/](dags/) |
| Database | PostgreSQL 16, primary + read replica | localhost:5432 / 5433 | [warehouse_schema.sql](dags/sql/warehouse_schema.sql) |
| Dashboards | Metabase v0.50.20.3 | http://localhost:3000 | [setup_metabase.py](config/metabase/setup_metabase.py) |
| Alert mailbox | Mailpit | http://localhost:8025 | [alerts.py](dags/common/alerts.py) |
| CI/CD | GitHub Actions | | [main.yml](.github/workflows/main.yml) |

Everything starts with [docker-compose.yml](docker-compose.yml). The settings live in
[.env.example](.env.example) (copied to `.env`, which is never committed).

The platform covers six reliability requirements: watermarking, a database that goes offline,
anomaly detection, proactive monitoring, read/write separation, and idempotency (the same data is
never loaded twice).

## 2. Architecture

```mermaid
flowchart LR
    G[Data generator<br/>fake sales CSVs] -->|upload| M[MinIO<br/>raw files + outbox]
    M -->|clean| A[Airflow<br/>4 DAGs, checks]
    A -->|alert| P[Mailpit<br/>alert emails]
    A -->|load| DB[(Primary DB<br/>all writes)]
    DB -->|stream copy| R[(Replica DB<br/>read-only copy)]
    R -->|read| MB[Metabase<br/>2 dashboards]
```

Airflow is the centre. It reads files from MinIO, writes only to the primary database and sends
alerts to Mailpit. The replica copies the primary all the time, so dashboard queries never slow down
loading.

| Part | Files |
|---|---|
| Data generator | [generate_sales.py](data_generator/generate_sales.py), [catalog.py](data_generator/catalog.py), [orders.py](data_generator/orders.py), [mistakes.py](data_generator/mistakes.py), [output.py](data_generator/output.py), [Dockerfile](data_generator/Dockerfile) |
| Airflow image | [Dockerfile](config/airflow/Dockerfile), [requirements.txt](config/airflow/requirements.txt) |
| Databases | [01-create-databases.sh](config/postgres/meta-init/01-create-databases.sh), [01-init-warehouse.sh](config/postgres/warehouse-init/01-init-warehouse.sh), [entrypoint.sh](config/postgres/replica/entrypoint.sh) (replica) |
| Metabase setup | [setup_metabase.py](config/metabase/setup_metabase.py), [metabase_api.py](config/metabase/metabase_api.py), [sales_questions.py](config/metabase/sales_questions.py), [health_questions.py](config/metabase/health_questions.py), [Dockerfile](config/metabase/Dockerfile) |
| Start-up helper | [wait_for_stack.sh](scripts/wait_for_stack.sh), [Makefile](Makefile) |

## 3. Pipeline

Four Airflow DAGs run the platform. The two sales DAGs pass work through a safe waiting area in
MinIO (the outbox), so cleaning never depends on the database being up.

| DAG | Schedule | What it does |
|---|---|---|
| [sales_ingest](dags/sales_ingest_dag.py) | every 5 minutes | Finds new CSV files, cleans each one, puts clean batches in the outbox, moves the ingest watermark |
| [sales_load](dags/sales_load_dag.py) | right after ingest, and every 5 minutes | Checks each batch, loads it or quarantines it, updates daily totals, runs quality rules |
| [platform_health](dags/platform_health_dag.py) | every 2 minutes | Checks MinIO, both databases, replication, freshness and disk; sends one email per check when something changes |
| [daily_report](dags/daily_report_dag.py) | 06:00 UTC (08:00 Juba time) | Emails a summary of yesterday |

The shared helper code is in [dags/common/](dags/common/):

| File | What it does |
|---|---|
| [config.py](dags/common/config.py) | All settings and limits |
| [storage.py](dags/common/storage.py) | Read, write and move files in MinIO; the outbox |
| [cleaning.py](dags/common/cleaning.py) | The cleaning rules |
| [watermarks.py](dags/common/watermarks.py) | The three watermarks |
| [checks.py](dags/common/checks.py) | Anomaly checks |
| [database.py](dags/common/database.py) | Connect with retries, read |
| [loading.py](dags/common/loading.py) | Save batches, daily totals, health results |
| [health.py](dags/common/health.py), [health_minio.py](dags/common/health_minio.py), [health_database.py](dags/common/health_database.py) | Health checks |
| [alerts.py](dags/common/alerts.py) | Email alerts |

Each `sales_ingest` run looks for new files every 15 seconds for up to 3 minutes, so a file is
usually loaded within 2 minutes and never more than about 5.

All four DAGs are active and healthy in Airflow:

![Airflow DAGs list](docs/images/airflow_dags.png)

## 4. Reliability

| Requirement | How it works | Where |
|---|---|---|
| Watermarking | Ingest watermark (in MinIO) never moves past a failed file; event-time watermark (newest order minus 48 hours) marks late orders; daily-totals watermark updates only the days that changed | [watermarks.py](dags/common/watermarks.py) |
| Idempotency | File fingerprint (etag) checked in `etl_file_log`; `ON CONFLICT (order_id)`; one transaction per batch | [loading.py](dags/common/loading.py), [database.py](dags/common/database.py) |
| Database offline | Batches wait in the MinIO outbox; connections retry with growing waits; loading resumes by itself | [storage.py](dags/common/storage.py), [database.py](dags/common/database.py) |
| Anomaly detection | Reject, late and duplicate rates, file volume (robust z-score), price outliers, schema drift, empty fields, new categories; critical problems quarantine the batch | [checks.py](dags/common/checks.py) |
| Proactive monitoring | Early warnings (for example at 50% of the 30-minute freshness limit) and days until the disk fills | [health_minio.py](dags/common/health_minio.py), [health_database.py](dags/common/health_database.py) |
| Read/write separation | Airflow writes to the primary; Metabase reads the replica with a read-only `analyst` user | [01-init-warehouse.sh](config/postgres/warehouse-init/01-init-warehouse.sh), [entrypoint.sh](config/postgres/replica/entrypoint.sh) |

## 5. Dashboards

The setup script ([setup_metabase.py](config/metabase/setup_metabase.py)) builds both dashboards
automatically: 22 charts, all reading from the replica. Open them at http://localhost:3000 under
**Our analytics**.

### Sales Performance

Charts defined in [sales_questions.py](config/metabase/sales_questions.py).

The test data gave 478.3k revenue from 3,441 completed orders by 375 customers, an average order of
$139.01 and a 12.49% cancel or refund rate. The jump at the end of the daily revenue line comes from
the test data: 90 days of history spread thinly, then today's 1,500 orders on one or two days.

![Sales KPIs and daily revenue](docs/images/sales_kpis.png)

![Revenue by category and by channel](docs/images/sales_category_channel.png)

![Revenue by country and top 10 products](docs/images/sales_country_products.png)

![Monthly revenue and pipeline runs](docs/images/sales_monthly_runs.png)

### Platform Health

Charts defined in [health_questions.py](config/metabase/health_questions.py).

All 16 health checks were `ok`. After the anomaly tests, the dashboard showed two price warnings
(the files were loaded and flagged) and one critical problem (the file was quarantined).

![Platform status](docs/images/health_status.png)

![Anomalies per day and late orders per day](docs/images/health_anomalies.png)

![Recent anomalies](docs/images/health_recent_anomalies.png)

![Warehouse latency and freshness](docs/images/health_latency.png)

## 6. Alerts

Alerts go to Mailpit (http://localhost:8025), a test mailbox inside Docker, so no real email account
is used. Each health check sends one email listing every new problem, and one when things are fixed.
A quarantined batch and a failed task each send their own email. The same alert is not repeated for
30 minutes. The code is in [alerts.py](dags/common/alerts.py).

| Event | Level |
|---|---|
| Bad data quarantined | CRITICAL |
| Health check problems (database down, replica behind, data waiting too long) | CRITICAL or WARNING |
| Problems fixed | RESOLVED |
| A pipeline task fails | WARNING, or CRITICAL when the database is the cause |
| Daily summary | every morning at 08:00 Juba time |

The quarantine alert for the `bad_batch` test file (80.4% invalid rows):

![CRITICAL email: bad data quarantined](docs/images/alert_quarantine.png)

The daily summary email:

![Daily summary email](docs/images/alert_daily_summary.png)

## 7. Testing and problems fixed

The code passes 57 unit tests and 13 end-to-end tests, run against a live Airflow scheduler with a
real primary and replica database. The end-to-end tests include a database outage: data waits in
MinIO and loads by itself when the database returns.

| Tests | Files |
|---|---|
| Unit tests | [test_cleaning.py](tests/unit/test_cleaning.py), [test_checks.py](tests/unit/test_checks.py), [test_watermarks.py](tests/unit/test_watermarks.py), [test_generator.py](tests/unit/test_generator.py), [test_database_health_alerts.py](tests/unit/test_database_health_alerts.py), [test_dag_integrity.py](tests/unit/test_dag_integrity.py) |
| End-to-end tests | [test_data_flow.py](tests/integration/test_data_flow.py), [test_outage.py](tests/integration/test_outage.py), [helpers.py](tests/integration/helpers.py) |
| Test setup | [conftest.py](tests/conftest.py), [requirements.txt](tests/requirements.txt), [pyproject.toml](pyproject.toml) |
| CI pipeline | [main.yml](.github/workflows/main.yml) |

| Test on the running platform | Result |
|---|---|
| Clean start, 5 files (4,500 rows) | 4,221 rows loaded, 287 rejected, each file loaded once |
| Count again 10 minutes later, no new files | Unchanged: nothing loaded twice |
| `price_spike` file (8% of prices 10 times too high) | Loaded, flagged as a warning |
| `bad_batch` file (80.4% invalid rows) | Quarantined, CRITICAL email sent |
| Database stopped, then started | One CRITICAL email, then one RESOLVED email |

| Problem found | Cause | Fix |
|---|---|---|
| Failed-task emails every 5 minutes | `move_watermark` in [sales_ingest_dag.py](dags/sales_ingest_dag.py) crashed when no new files arrived | The step now skips when there is nothing new |
| Too many alert emails | One email per check, plus a repeat of failed-task emails | One email per health check ([platform_health_dag.py](dags/platform_health_dag.py)); the duplicate check was removed |
| Metabase would not start | Bug in v0.50.20 needing superuser rights | Pinned the patched v0.50.20.3 in [docker-compose.yml](docker-compose.yml) |
| MinIO image unavailable | MinIO removed its Docker images in 2026 | Switched to Silo, a free build of MinIO |
| Personal email in alerts and screenshots | Gmail used for testing | Mailpit test mailbox; screenshots covered |

The alerts caught the first bug before the switch to Mailpit (these came from a Gmail test, address
covered). Each failed run sent a WARNING:

![WARNING email: move_watermark task failed](docs/images/alert_task_failed_warning.png)

Then the health check sent a CRITICAL for too many failed tasks:

![CRITICAL email: 12 failed tasks in the last hour](docs/images/alert_failed_tasks_critical.png)

The first email test, before Mailpit:

![Test email](docs/images/email_test.png)

## 8. Next improvements

- **Faster pickup:** MinIO bucket notifications could start the pipeline the moment a file lands.
- **Replay quarantine:** a small DAG to reload a quarantined batch after someone approves it.
- **dbt for the views:** versioned SQL models with built-in tests.
- **Clearer daily report:** separate processed-on-the-day figures from orders-dated-that-day.
- **Version upgrades:** Airflow 3 and a newer Metabase, each as its own project.
- **Real email for production:** a dedicated platform mail account, never a personal one.

See the [README](README.md) for how to start and use the platform.
