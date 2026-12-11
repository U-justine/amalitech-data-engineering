# Mini Data Platform

A small data system that collects sales files, cleans them, stores them safely, and turns them into
charts. It also watches itself and sends an email when something goes wrong.

The full project report, with screenshots of every part, is in [REPORT.md](REPORT.md).

## What is this lab?

Companies get new data every day: sales, orders, customers. Before anyone can use it, someone has to
collect it, check it, store it and show it in a way people can read. A **data platform** is the set
of tools that does this automatically.

This lab asked me to build a small but complete data platform that runs on one computer. It uses
four well-known free tools working together:

1. **MinIO** to receive and keep the raw files.
2. **Apache Airflow** to run the work automatically, step by step.
3. **PostgreSQL** to store the clean data in tables.
4. **Metabase** to show the data as dashboards (pages of charts).

All four run inside **Docker**, which packs each tool in its own box ("container") so the whole
system starts with one command on any computer. **GitHub Actions** checks the code automatically
every time it is uploaded to GitHub.

I then made the platform reliable, so it keeps working when things go wrong:

- it never loads the same data twice
- it remembers where it stopped (watermarks)
- it keeps working when the database is switched off, and catches up afterwards
- it spots strange data and holds it back
- it warns early, before small problems become big ones
- it keeps writing and reading separate, so dashboards never slow down loading

## The idea in everyday words

Think of a chain of shops that sends its daily sales sheets to head office:

| In the office | In this project | Tool |
|---|---|---|
| A **mailroom** receives the sales sheets and keeps the originals | Sales files (CSV) arrive and are stored | MinIO |
| A **clerk** checks each sheet, fixes small mistakes, and sets aside sheets that are badly wrong | Cleaning, checking, quarantine | Airflow |
| A **filing cabinet** holds the clean records | The database | PostgreSQL |
| A **photocopy of the cabinet** that managers read from, so nobody disturbs the clerk | The read-only copy (replica) | PostgreSQL |
| A **noticeboard** with charts for managers | Dashboards | Metabase |
| An **alarm bell** that rings when something is wrong | Alert emails | Mailpit (a test mailbox) |

Because there are no real shops, a small program ([data_generator/](data_generator/)) makes
realistic fake sales files, with some mistakes added on purpose to prove the checks work.

```mermaid
flowchart LR
    G[Fake sales files] -->|arrive| M[MinIO<br/>mailroom]
    M -->|checked and cleaned| A[Airflow<br/>the clerk]
    A -->|alarm| P[Mailpit<br/>alert emails]
    A -->|clean data saved| DB[(PostgreSQL<br/>filing cabinet)]
    DB -->|live copy| R[(Replica<br/>photocopy)]
    R -->|read| MB[Metabase<br/>dashboards]
```

## What each part does

| Part | Tool | In plain words | Open it |
|---|---|---|---|
| File storage | MinIO | Keeps every file that arrives, like a shared folder | http://localhost:9001 |
| Automation | Apache Airflow | Runs each step on a timer and retries when something fails | http://localhost:8080 |
| Database | PostgreSQL (main + copy) | Stores clean data in tables you can search | `localhost:5432` / `localhost:5433` (not web pages) |
| Dashboards | Metabase | Turns the tables into charts | http://localhost:3000 |
| Alerts | Mailpit | A test mailbox that shows every alert email | http://localhost:8025 |
| Automatic checks (CI/CD) | GitHub Actions | Tests every upload, then builds and delivers the new version | GitHub → **Actions** tab |

Logins: Airflow `admin` / `admin_pw` · MinIO `minioadmin` / `minioadmin_pw` · Metabase `admin@example.com` / `Metabase_admin_pw1`

## Words you will see

| Word | Meaning |
|---|---|
| **Pipeline** | A chain of automatic steps that moves data from where it arrives to where it is used |
| **DAG** | Airflow's name for one pipeline: a list of steps and the order to run them in |
| **CSV file** | A simple table saved as text, one row per line, like a spreadsheet |
| **Database** | A program that stores tables and answers questions about them quickly |
| **Replica** | A live copy of the database, kept up to date every second, used only for reading |
| **Dashboard** | A page of charts that updates itself |
| **Watermark** | A bookmark: it remembers how far the work got, so nothing is missed or done twice |
| **Idempotent** | Doing the same thing twice gives the same result as doing it once: no duplicates |
| **Anomaly** | Data that looks wrong or unusual, for example a price ten times higher than normal |
| **Quarantine** | Putting a bad file aside instead of loading it, so it cannot spoil the real data |
| **Outbox** | A waiting area for cleaned data, used when the database is busy or switched off |
| **Docker / container** | A way to pack a program with everything it needs, so it runs the same on any computer |
| **CI/CD** | Automatic checks (and builds) that run every time code is uploaded |

---

## How to run it

*This part is for someone who wants to start the platform on their own computer.*

You need Docker Desktop with **6 GB of memory or more** (Settings → Resources).

1. Make your settings file from the template [.env.example](.env.example):
   ```bash
   cp .env.example .env        # Windows PowerShell: Copy-Item .env.example .env
   ```
2. Make a secret key for Airflow and paste it after `AIRFLOW_FERNET_KEY=` in `.env`:
   ```bash
   python -c "import base64,os;print(base64.urlsafe_b64encode(os.urandom(32)).decode())"
   ```
3. Start everything, then wait until every service says "healthy" (5 to 15 minutes the first time):
   ```bash
   docker compose up -d --build
   docker compose ps
   ```
4. Add sales data and build the dashboards:
   ```bash
   docker compose --profile generator run --rm data-generator --backfill --files 2 --rows 1500  # 90 days of history
   docker compose --profile generator run --rm data-generator --files 3 --rows 500              # today's sales
   docker compose --profile setup run --rm metabase-setup                                       # dashboards
   ```

From then on, the platform picks up new files by itself every 5 minutes. If you have `make`, the
[Makefile](Makefile) has short versions: `make up`, `make seed-history`, `make generate`,
`make dashboard`, `make health`, `make report`.

## Email alerts

Alerts go to a **test mailbox** (Mailpit) inside Docker, so no real email account is used. Open
http://localhost:8025 to read them. Each health check sends **one** email listing every new problem,
and one more when the problems are fixed. The same alert is not repeated for 30 minutes.

| When | Example email subject |
|---|---|
| Bad data is held back | [CRITICAL] Mini Data Platform: Bad data quarantined: incoming/sales_07.csv was NOT loaded |
| Health check finds problems | [CRITICAL] Mini Data Platform: Health check: 2 problem(s) found |
| Problems are fixed | [RESOLVED] Mini Data Platform: Health check: 2 fixed |
| A step of the pipeline fails | [WARNING] Mini Data Platform: Airflow task failed: sales_load -> load_batches (try 2) |
| Every morning at 08:00 (Juba time) | Mini Data Platform: daily summary for 08 December 2026 |

To send real emails instead, put a mail account made for the platform (never a personal one) in the
email settings of `.env`, then run `docker compose up -d`.

What the emails look like:

![Bad data quarantined email](docs/images/alert_quarantine.png)

![Daily summary email](docs/images/alert_daily_summary.png)

---

## How the pipeline works

There are four pipelines (DAGs). Each one is a single file in [dags/](dags/).

### 1. [sales_ingest](dags/sales_ingest_dag.py): clean new files (every 5 minutes)

1. **Find new files** that arrived after the bookmark (the *ingest watermark*).
2. **Clean each file**:
   - tidy text, so `" usa "` becomes `United States`
   - fix numbers, so `"$1,299.00"` becomes `1299.0` and `"15%"` becomes `0.15`
   - set aside broken rows, with the reason
   - remove duplicate rows
   - calculate the amounts
3. **Put the clean result in the outbox** and move the bookmark forward.

This step never touches the database, so it keeps working even when the database is off.

### 2. [sales_load](dags/sales_load_dag.py): save clean data in the database (right after step 1)

1. **Connect to the database.** If it is off, Airflow tries again after 30 seconds, 1, 2 and 4
   minutes, while the data waits safely in the outbox.
2. **For each waiting batch, oldest first:**
   - mark **late orders** (orders more than 48 hours older than the newest one seen)
   - run the **data checks** (see the table below)
   - save everything **in one go**: either all of it is saved, or none of it
   - a batch with a **critical** problem is **quarantined** instead, and an email is sent
3. **Update the daily totals**, only for days that got new data.
4. **Check that the numbers add up.**

### 3. [platform_health](dags/platform_health_dag.py): watch for trouble (every 2 minutes)

Checks the databases, the copy, connections, disk space, waiting files and how fresh the data is. It
warns **before** things break, saves the results for the Platform Health dashboard, and sends emails.

### 4. [daily_report](dags/daily_report_dag.py): morning summary (08:00 Juba time)

Emails yesterday's figures: files, rows, revenue, data problems and the platform's health.

---

## How it stays reliable

**It remembers where it stopped (watermarks).** Three bookmarks: one for files already cleaned, one
for which orders count as late, and one for which days need new totals. See
[watermarks.py](dags/common/watermarks.py).

**It never loads the same data twice (idempotency).** Each file has a fingerprint that is checked
before loading, and an order that arrives again updates the existing row instead of adding a copy.
See [loading.py](dags/common/loading.py).

**It survives a database outage.** Cleaning and saving are separate steps with a waiting area (the
outbox) between them. If the database is off, clean data waits in MinIO and is saved automatically
when the database is back. See [database.py](dags/common/database.py).

**Writing and reading are separate.** Airflow writes to the main database. The dashboards read from a
live copy with a read-only login, so heavy charts never slow down loading. See
[01-init-warehouse.sh](config/postgres/warehouse-init/01-init-warehouse.sh).

**It catches bad data before it is saved.** See [checks.py](dags/common/checks.py).

| Check | Warning | Critical (file held back) |
|---|---|---|
| Rows that fail the checks | 10% | 30% |
| Late orders | 10% | 50% |
| Duplicate rows | 10% | – |
| Prices 3 times away from normal | any | 20% of orders |
| File much bigger or smaller than usual | yes | – |
| Unexpected new column | yes | – |
| Field mostly empty (email, channel, payment) | 20% | – |
| Missing required column | – | always |

**It warns early.** See [health_database.py](dags/common/health_database.py) and
[health_minio.py](dags/common/health_minio.py).

| What is watched | Warning | Critical |
|---|---|---|
| Database answers, and how fast | 250 ms or copy down | down or 2 seconds |
| How far the copy is behind | 16 MB | 256 MB |
| Connections in use | 70% | 90% |
| Very slow queries (over 5 minutes) | 1 | 5 |
| Disk full in… | less than 14 days | less than 3 days |
| Files waiting to be processed | 10 minutes | 30 minutes |
| Freshness limit used (30 minutes) | 50% | 100% |

All the limits are in one file: [dags/common/config.py](dags/common/config.py).

## Try the failure tests

```bash
make anomaly TYPE=bad_batch     # held back + email
make anomaly TYPE=price_spike   # saved, with a warning
make db-down                    # switch off the main database → email: problem found
make generate                   # new data waits in the outbox
make db-up                      # saved by itself → email: fixed
```

## Code map

Click any folder or file to open it.

- **[.github/workflows/](.github/workflows/)**: GitHub Actions
  - [ci.yml](.github/workflows/ci.yml): CI: lint, tests, image builds, full platform test
  - [cd.yml](.github/workflows/cd.yml): CD: publish the images, deploy to the test server
- **[config/](config/)**: Docker setup for each service
  - **[airflow/](config/airflow/)**: Airflow image
    - [Dockerfile](config/airflow/Dockerfile): builds the Airflow image with our code
    - [requirements.txt](config/airflow/requirements.txt): extra Python packages for Airflow
  - **[metabase/](config/metabase/)**: builds the dashboards automatically
    - [Dockerfile](config/metabase/Dockerfile): image for the setup job
    - [setup_metabase.py](config/metabase/setup_metabase.py): main steps: log in, connect, build dashboards
    - [metabase_api.py](config/metabase/metabase_api.py): small helpers that call the Metabase API
    - [sales_questions.py](config/metabase/sales_questions.py): the 12 Sales Performance charts
    - [health_questions.py](config/metabase/health_questions.py): the 10 Platform Health charts
  - **[postgres/](config/postgres/)**: database start-up scripts
    - **[meta-init/](config/postgres/meta-init/)**: Airflow and Metabase databases
      - [01-create-databases.sh](config/postgres/meta-init/01-create-databases.sh): creates their databases and users
    - **[warehouse-init/](config/postgres/warehouse-init/)**: sales database
      - [01-init-warehouse.sh](config/postgres/warehouse-init/01-init-warehouse.sh): roles: read-write, read-only, replication
    - **[replica/](config/postgres/replica/)**: read replica
      - [entrypoint.sh](config/postgres/replica/entrypoint.sh): copies the primary and keeps it in sync
- **[dags/](dags/)**: the Airflow pipelines
  - [.airflowignore](dags/.airflowignore): tells Airflow to skip common/ and sql/
  - [sales_ingest_dag.py](dags/sales_ingest_dag.py): step 1: find + clean new files, put them in the outbox
  - [sales_load_dag.py](dags/sales_load_dag.py): step 2: outbox, checks, database
  - [platform_health_dag.py](dags/platform_health_dag.py): health checks every 2 minutes
  - [daily_report_dag.py](dags/daily_report_dag.py): summary email every morning
  - **[common/](dags/common/)**: helper code shared by the DAGs
    - [__init__.py](dags/common/__init__.py): marks the folder as a Python package
    - [config.py](dags/common/config.py): ALL settings and limits
    - [storage.py](dags/common/storage.py): MinIO: list, read, write, move files; the outbox
    - [cleaning.py](dags/common/cleaning.py): the cleaning rules
    - [checks.py](dags/common/checks.py): data checks (anomaly detection)
    - [watermarks.py](dags/common/watermarks.py): the three watermarks
    - [database.py](dags/common/database.py): connect (with retries) and read
    - [loading.py](dags/common/loading.py): save batches, daily totals, health results
    - [health.py](dags/common/health.py): health check basics
    - [health_minio.py](dags/common/health_minio.py): checks on MinIO and data freshness
    - [health_database.py](dags/common/health_database.py): checks on the databases and replication
    - [alerts.py](dags/common/alerts.py): email alerts
  - **[sql/](dags/sql/)**: database objects
    - [warehouse_schema.sql](dags/sql/warehouse_schema.sql): tables and views
- **[data_generator/](data_generator/)**: makes fake sales files (with deliberate mistakes)
  - [Dockerfile](data_generator/Dockerfile): image for the generator
  - [requirements.txt](data_generator/requirements.txt): its Python packages
  - [generate_sales.py](data_generator/generate_sales.py): main program and command options
  - [catalog.py](data_generator/catalog.py): products, countries, test anomaly types
  - [orders.py](data_generator/orders.py): makes customers and orders
  - [mistakes.py](data_generator/mistakes.py): adds mistakes on purpose
  - [output.py](data_generator/output.py): writes CSV files to MinIO or a folder
- **[docs/images/](docs/images/)**: screenshots used in REPORT.md and README.md
- **[scripts/](scripts/)**: helper scripts
  - [wait_for_stack.sh](scripts/wait_for_stack.sh): waits until every service is healthy
- **[tests/](tests/)**: unit tests + end-to-end tests
  - [conftest.py](tests/conftest.py): shared test setup
  - [requirements.txt](tests/requirements.txt): packages needed for the tests
  - **[unit/](tests/unit/)**: quick tests, no Docker needed
    - [test_cleaning.py](tests/unit/test_cleaning.py): cleaning rules
    - [test_checks.py](tests/unit/test_checks.py): anomaly checks
    - [test_watermarks.py](tests/unit/test_watermarks.py): watermarks
    - [test_generator.py](tests/unit/test_generator.py): data generator
    - [test_database_health_alerts.py](tests/unit/test_database_health_alerts.py): database retries, health checks, emails
    - [test_dag_integrity.py](tests/unit/test_dag_integrity.py): all 4 DAGs load without errors
  - **[integration/](tests/integration/)**: tests on the running platform
    - [helpers.py](tests/integration/helpers.py): shared helpers
    - [test_data_flow.py](tests/integration/test_data_flow.py): the whole data flow, file to dashboard
    - [test_outage.py](tests/integration/test_outage.py): the database goes down and comes back
- [.env.example](.env.example): settings template, copied to .env (never committed)
- [.gitattributes](.gitattributes): line endings for Windows and Linux
- [.gitignore](.gitignore): files git ignores (.env, caches)
- [docker-compose.yml](docker-compose.yml): starts every service
- [Makefile](Makefile): short commands (make up, make test-unit...)
- [pyproject.toml](pyproject.toml): code style settings (ruff)
- [README.md](README.md): how to start and use the platform
- [REPORT.md](REPORT.md): project report with screenshots

## Versions

The versions are pinned on purpose, so the platform builds the same way every time:
Airflow 2.10, PostgreSQL 16, Metabase v0.50, and Silo (a MinIO build) for file storage.
Newer versions exist. Airflow 3 changes how DAGs are written, so upgrading it is its own project.

## Tests

Automatic tests prove each part works. The quick ones need no Docker:

```bash
pip install -r tests/requirements.txt
pytest tests/unit                                             # fast, no Docker needed
RUN_INTEGRATION=1 pytest tests/integration -m "not outage"    # needs the platform running
RUN_INTEGRATION=1 pytest tests/integration -m outage          # stops/starts the database
```

GitHub runs all of these automatically on every upload: see
[Automatic checks and delivery (CI/CD)](#automatic-checks-and-delivery-cicd).

## Automatic checks and delivery (CI/CD)

In plain words: **CI** (continuous integration) means every time code is uploaded to GitHub, a robot
checks that nothing is broken. **CD** (continuous delivery) means that when the checks pass, the robot
also packs the new version and installs it on a test server. They are two separate files, and
GitHub runs them by itself:

- [.github/workflows/ci.yml](.github/workflows/ci.yml): **CI**, the checks (steps 1 to 4)
- [.github/workflows/cd.yml](.github/workflows/cd.yml): **CD**, publish and install (steps 5 and 6)

```mermaid
flowchart LR
    subgraph CI [CI: ci.yml, every upload]
        L[1. Lint<br/>style checks] --> B[3. Build<br/>3 Docker images]
        T[2. Unit tests<br/>57 quick tests] --> I
        B --> I[4. Full platform test<br/>data flow + outage]
    end
    subgraph CD [CD: cd.yml, after CI passes]
        P[5. Publish<br/>images to GitHub] --> D[6. Deploy<br/>to test server]
    end
    U[Code uploaded<br/>to GitHub] --> L
    U --> T
    I -->|all passed| P
```

| Step | What it checks or does | File |
|---|---|---|
| 1. Lint | Python style ([ruff](pyproject.toml)), the three Dockerfiles, the shell scripts and [docker-compose.yml](docker-compose.yml) | [ci.yml](.github/workflows/ci.yml) |
| 2. Unit tests | Runs the 57 quick tests in [tests/unit/](tests/unit/) | [ci.yml](.github/workflows/ci.yml) |
| 3. Build | Builds the Airflow, data generator and Metabase setup images, and checks that all 4 pipelines load | [ci.yml](.github/workflows/ci.yml) |
| 4. Full platform test | Starts every service, sends sales files, checks they reach the database and the dashboards, then switches the database off and on ([tests/integration/](tests/integration/)) | [ci.yml](.github/workflows/ci.yml) |
| 5. Publish | Builds the 3 images from the exact version CI tested and publishes them to GitHub Packages | [cd.yml](.github/workflows/cd.yml) |
| 6. Deploy | Installs the new version on the test server | [cd.yml](.github/workflows/cd.yml) |

CD only starts when every CI step has **passed**, so broken code is never published or installed.
The last job of [ci.yml](.github/workflows/ci.yml) starts [cd.yml](.github/workflows/cd.yml), so
CD runs on every branch, including `mini-data-platform`. Pull requests only run the checks.

**Where to see it:** open the repository on GitHub and click the **Actions** tab. On the left there
are two workflows, **CI** and **CD**. Each upload shows one CI run, with a green tick when every step
passes or a red cross on the step that failed. Click a step to read its log. The CD steps appear at
the end of the same run, as **CD / Publish ...** and **CD / Deploy to test environment**. The
published images are on the repository's main page, under **Packages**.

**Step 6 (Deploy)** also needs a test server set up in GitHub (Settings → Environments → `test`, with the secrets
`TEST_HOST`, `TEST_USER`, `TEST_SSH_KEY` and `TEST_ENV_FILE`). Without a server it is skipped with a
warning, so nothing is installed by accident.

**Current state:** all CI steps pass, then CD publishes the 3 images (run 7, about 7 minutes). The four failed runs
before it, and how each was fixed, are explained in
[REPORT.md, section 8](REPORT.md#8-automatic-checks-and-delivery-cicd).

![CI run 7: every check passed, then CD ran](docs/images/cd_first_run.png)

## Troubleshooting

Common problems and how to fix them:

| Problem | Fix |
|---|---|
| Docker says `.env` is invalid | Recreate it from [.env.example](.env.example): `Copy-Item .env.example .env -Force` (don't append lines with PowerShell `echo`, which writes the wrong encoding) |
| Port already in use | Change the `*_HOST_PORT` values in `.env` |
| No emails | Check the SMTP and EMAIL settings in `.env`, run `docker compose up -d`, then look for "Email failed" in the Airflow logs |
| A batch is in `staging/quarantine/` | See why in the Platform Health dashboard. Fix the source and upload the file again |
| Replica won't start | The primary must be healthy first: `docker logs mdp-warehouse-replica` |
| Metabase is "unhealthy" | Give Docker 6 GB of memory, then `docker compose restart metabase`. Check `docker compose logs metabase` |
| `add ... to .env` error | Your `.env` is missing a new setting. Compare it with [.env.example](.env.example) |
