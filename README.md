# Mini Data Platform

A small but complete data platform that runs on your computer with Docker.
Sales files go in one end, and dashboards and email alerts come out the other.

The project report, with screenshots of every part, is in [REPORT.md](REPORT.md).

```
 data_generator ──CSV──▶ MinIO ──▶ Airflow ──▶ PostgreSQL ──▶ Metabase
                        (files)   (pipeline)   (database)     (dashboards)
                                      │
                                      └──▶ Email (alerts + daily summary)
```

| Part | Tool | What it does | Open it |
|---|---|---|---|
| Storage | MinIO | Holds the raw CSV files (works like Amazon S3) | http://localhost:9001 |
| Processing | Apache Airflow | Runs the pipeline steps on a schedule | http://localhost:8080 |
| Database | PostgreSQL (primary + replica) | Stores the clean data | localhost:5432 / 5433 |
| Dashboards | Metabase | Charts and KPIs | http://localhost:3000 |
| Alerts | Email (Mailpit test mailbox) | Tells you when something goes wrong | http://localhost:8025 |

Logins: Airflow `admin` / `admin_pw` · MinIO `minioadmin` / `minioadmin_pw` · Metabase `admin@example.com` / `Metabase_admin_pw1`

---

## Start it

You need Docker Desktop with **6 GB of memory or more** (Settings → Resources).
Metabase alone uses about 1.5 GB.

```bash
cp .env.example .env        # Windows PowerShell: Copy-Item .env.example .env
```

Make an Airflow key and paste it after `AIRFLOW_FERNET_KEY=` in `.env`:

```bash
python -c "import base64,os;print(base64.urlsafe_b64encode(os.urandom(32)).decode())"
```

Then start everything:

```bash
docker compose up -d --build
docker compose ps           # wait until every service says "healthy" (5–15 min the first time)
```

Then load some data and build the dashboards:

```bash
docker compose --profile generator run --rm data-generator --backfill --files 2 --rows 1500  # 90 days of history
docker compose --profile generator run --rm data-generator --files 3 --rows 500              # today's orders
docker compose --profile setup run --rm metabase-setup                                       # dashboards
```

The pipeline picks up new files by itself every 5 minutes. If you have `make`, there are short versions:
`make up`, `make seed-history`, `make generate`, `make dashboard`, `make health`, `make report`.

## Email alerts

Alerts are emailed to a **test mailbox** (Mailpit) that runs inside Docker. No real email
account is used. Open http://localhost:8025 to read every alert the platform sends.

To send real emails instead, change the email settings in `.env` to a mail account made for
the platform (not a personal one), then run `docker compose up -d`. For Gmail use
`SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587`, `SMTP_USE_TLS=true` and an app password.

You will get an email when:

| Event | Email subject |
|---|---|
| A database goes down | [CRITICAL] Mini Data Platform: primary database DOWN - new data is waiting safely in MinIO |
| A pipeline task fails | [WARNING] Mini Data Platform: Airflow task failed: sales_load -> load_batches (try 2) |
| Bad data is quarantined | [CRITICAL] Mini Data Platform: Bad data quarantined: incoming/sales_07.csv was NOT loaded |
| An early warning appears | [WARNING] Mini Data Platform: oldest unloaded data has used 55% of the 30-minute SLA |
| A problem is fixed | [RESOLVED] Mini Data Platform: warehouse_primary is back to normal |
| Every morning at 08:00 (Juba time) | Mini Data Platform: daily summary for 08 December 2026 |

The same alert isn't repeated for 30 minutes (`ALERT_COOLDOWN_MINUTES`). Without email settings,
alerts still appear in the Airflow logs and in MinIO under `monitoring/alerts/`.

### What the emails look like

A test email, sent with:
`docker compose exec -w /opt/airflow/dags airflow-scheduler python -c "from common import alerts; alerts.send_email('[TEST] Mini Data Platform: email works', 'Test email from the Mini Data Platform.')"`

![Test email](docs/images/email_test.png)

The alerts caught a real bug. When no new files arrived, the `move_watermark` step crashed with
`'NoneType' object is not iterable`. Airflow sent a WARNING for the failed task:

![Task failed warning](docs/images/alert_task_failed_warning.png)

Because it failed on every run, the health check then sent a CRITICAL alert for too many failures:

![Too many failed tasks](docs/images/alert_failed_tasks_critical.png)

The fix: `move_watermark` now skips quietly when there are no new files. The "failed tasks
in the last hour" check was then removed, because each failed task already sends its own email.

---

## How the pipeline works

There are four Airflow DAGs. Each one is a single file in `dags/`.

### 1. `sales_ingest`: clean new files (every 5 min)
1. **find_new_files** looks in `incoming/` for files newer than the *ingest watermark*.
2. **clean_file** cleans each file:
   - tidy text, so `" usa "` becomes `United States`
   - fix numbers, so `"$1,299.00"` becomes `1299.0` and `"15%"` becomes `0.15`
   - reject broken rows, with a reason
   - remove duplicates
   - calculate amounts

   The result goes to the **outbox** (`staging/outbox/`).
3. **move_watermark** remembers how far it got.

This step **never uses the database**, so it keeps working while the database is down.

### 2. `sales_load`: put clean data in the database (starts right after ingest)
1. **prepare_database** connects and creates tables if needed. If the database is down, Airflow retries
   after 30s, 1m, 2m and 4m, and the data waits safely in the outbox.
2. **load_batches** works through each batch, oldest first:
   - mark **late orders**: orders older than the newest order seen, minus 48 hours
   - run the **data checks**
   - save rows, problems and the file log in **one transaction**, so it's all or nothing
   - a batch with a **critical** problem is **quarantined** instead of loaded, and an email is sent
3. **update_daily_totals** recalculates only the days that got new rows.
4. **quality_checks** confirms the numbers add up.

### 3. `platform_health`: watch for trouble (every 2 min)
It checks the databases, replication, connections, disk growth, waiting files and the freshness SLA. It
warns **before** things break (see the table below), saves results for the dashboard, and sends email alerts.

### 4. `daily_report`: morning summary (08:00 Juba / 06:00 UTC)

---

## The four ideas that make it reliable

**Watermarks remember progress.**
- *Ingest watermark* (in MinIO): the newest file already cleaned. It never moves past a file that failed,
  so nothing is skipped.
- *Event-time watermark* (in the database): newest order − 48 h. Older orders are flagged as **late**.
- *Daily-totals watermark*: only days with new rows are recalculated.

Re-sending the same file or orders never creates duplicates, because the database updates the existing row
instead of adding a copy.

**The database can be offline.** Cleaning and loading are separate steps with a buffer (the outbox)
between them. If the database is down, cleaned data piles up safely in MinIO and loads automatically when
the database comes back.

**Reads and writes are separate.** Airflow **writes** to the *primary* database. A *replica* (a live copy)
handles **reads**: Metabase uses it with a read-only login. If the primary is down, dashboards keep working.
If the replica is down, the pipeline reads from the primary instead.

**Data checks catch bad data before it's loaded.**

| Check | Warning | Critical (quarantined) |
|---|---|---|
| Rows that fail validation | 10% | 30% |
| Late orders | 10% | 50% |
| Duplicate rows | 10% | – |
| Prices 3× away from normal | any | 20% of orders |
| File much bigger/smaller than usual | yes | – |
| Unexpected new column | yes | – |
| Field mostly empty (email, channel, payment) | 20% | – |
| Missing required column | – | always |

**Early warnings** (`platform_health`):

| What | Warning | Critical |
|---|---|---|
| Database up? / response time | 250 ms or replica down | down or 2 s |
| Replica behind the primary | 16 MB | 256 MB |
| Connections in use | 70% | 90% |
| Queries running > 5 min | 1 | 5 |
| Disk full in… | < 14 days | < 3 days |
| Files waiting (incoming / outbox) | 10 min | 30 min |
| Freshness SLA used | 50% | 100% |
| Failed pipeline tasks (last hour) | 1 | 5 |

All limits live in **`dags/common/config.py`**.

---

## Try the failure scenarios

```bash
make anomaly TYPE=bad_batch     # quarantined + email alert
make anomaly TYPE=price_spike   # loaded, with a warning
make db-down                    # stop the primary database → email: DOWN
make generate                   # data waits in the outbox
make db-up                      # loads by itself → email: RESOLVED
```

## Code map

```text
dags/
├── sales_ingest_dag.py      step 1: find + clean new files → outbox
├── sales_load_dag.py        step 2: outbox → checks → database
├── platform_health_dag.py   health checks every 2 minutes
├── daily_report_dag.py      summary email every morning
├── common/
│   ├── config.py            ALL settings and limits
│   ├── storage.py           MinIO: list / read / write / move files, outbox
│   ├── cleaning.py          the cleaning rules
│   ├── checks.py            data checks (anomaly detection)
│   ├── watermarks.py        the three watermarks
│   ├── database.py          connect (with retries) and read
│   ├── loading.py           save batches, daily totals, health results
│   ├── health.py            health check basics
│   ├── health_minio.py      checks on MinIO and data freshness
│   ├── health_database.py   checks on the databases and replication
│   └── alerts.py            email alerts
└── sql/warehouse_schema.sql tables and views
data_generator/              makes fake sales files (with deliberate mistakes)
config/                      Docker setup for Postgres, Airflow, Metabase
tests/                       unit tests + end-to-end tests
```

## Versions

The versions are pinned on purpose, so the platform builds the same way every time:
Airflow 2.10, PostgreSQL 16, Metabase v0.50, and Silo (a MinIO build) for file storage.
Newer versions exist. Airflow 3 changes how DAGs are written, so upgrading it is its own project.

## Tests

```bash
pip install -r tests/requirements.txt
pytest tests/unit                                             # fast, no Docker needed
RUN_INTEGRATION=1 pytest tests/integration -m "not outage"    # needs the platform running
RUN_INTEGRATION=1 pytest tests/integration -m outage          # stops/starts the database
```

GitHub Actions (`.github/workflows/mini-data-platform.yml` at the repo root) runs all of these on every
push. It builds the Docker images, starts the whole platform, and runs the outage test.

## Troubleshooting

| Problem | Fix |
|---|---|
| Docker says `.env` is invalid | Recreate it: `Copy-Item .env.example .env -Force` (don't append lines with PowerShell `echo`, which writes the wrong encoding) |
| Port already in use | Change the `*_HOST_PORT` values in `.env` |
| No emails | Check the SMTP and EMAIL settings in `.env`, run `docker compose up -d`, then look for "Email failed" in the Airflow logs |
| A batch is in `staging/quarantine/` | See why in the Platform Health dashboard. Fix the source and upload the file again |
| Replica won't start | The primary must be healthy first: `docker logs mdp-warehouse-replica` |
| Metabase is "unhealthy" | Give Docker 6 GB of memory, then `docker compose restart metabase`. Check `docker compose logs metabase` |
| `add ... to .env` error | Your `.env` is missing a new setting. Compare it with `.env.example` |
