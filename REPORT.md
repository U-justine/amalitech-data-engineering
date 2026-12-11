# Mini Data Platform: Project Report

10 December 2026

## In one minute

I built a small **data platform**: a set of programs that work together to collect sales files,
check and clean them, store them safely, and show the results as charts. It runs on one computer
and starts with a single command.

On the final test run it collected **5 sales files**, saved **4,221 clean sales records**, set aside
**287 broken records**, and refused to load a file that was mostly wrong, sending an email to say so.
It also kept working when I switched its database off, and caught up by itself when I switched it
back on. Every upload to GitHub is now checked automatically, all the checks pass, and the
new version is then published by itself (see [section 8](#8-automatic-checks-and-delivery-cicd)).

No coding knowledge is needed to read this report. Technical words are explained in
[Words used in this report](#10-words-used-in-this-report). The README explains how to run it:
[README.md](README.md).

## 1. What the lab asked, and what I built

**The task:** build a mini data platform in Docker with four tools working together, and automate
the checks with GitHub Actions.

| Tool | Its job | In everyday words |
|---|---|---|
| MinIO | File storage | A mailroom that receives and keeps every file |
| Apache Airflow | Automation | A clerk who does the same steps on a timer, every time |
| PostgreSQL | Database | A filing cabinet of clean records |
| Metabase | Dashboards | A noticeboard of charts |
| GitHub Actions | Automatic checks | An inspector who tests the code every time it is uploaded |

**What I added** so the platform can be trusted:

1. It **never loads the same data twice**.
2. It **remembers where it stopped**, so nothing is missed.
3. It **keeps working when the database is off**, and catches up afterwards.
4. It **spots strange data** and holds it back.
5. It **warns early**, before small problems become big ones.
6. It **keeps writing and reading apart**, so charts never slow down the saving of data.
7. It **sends alert emails** to a test mailbox (Mailpit), so no personal email is used.

| Part | Address | Main files |
|---|---|---|
| File storage (MinIO) | http://localhost:9001 | [storage.py](dags/common/storage.py) |
| Automation (Airflow) | http://localhost:8080 | [dags/](dags/) |
| Database (PostgreSQL) | `localhost:5432` (main) and `localhost:5433` (copy): database ports, not web pages | [warehouse_schema.sql](dags/sql/warehouse_schema.sql) |
| Dashboards (Metabase) | http://localhost:3000 | [setup_metabase.py](config/metabase/setup_metabase.py) |
| Alert mailbox (Mailpit) | http://localhost:8025 | [alerts.py](dags/common/alerts.py) |
| Automatic checks (CI/CD) | GitHub → **Actions** tab | [ci.yml](.github/workflows/ci.yml), [cd.yml](.github/workflows/cd.yml) |

Everything starts from one file, [docker-compose.yml](docker-compose.yml). The settings template is
[.env.example](.env.example).

## 2. How it works, in everyday words

Imagine a chain of shops that sends its daily sales sheets to head office:

1. The sheets arrive in the **mailroom** (MinIO), which keeps the originals.
2. A **clerk** (Airflow) checks every sheet, fixes small mistakes such as "usa" written instead of
   "United States", and sets aside sheets that are badly wrong.
3. Clean records go into the **filing cabinet** (PostgreSQL).
4. A **photocopy of the cabinet** (the replica) is kept up to date every second. Managers read the
   photocopy, so they never get in the clerk's way.
5. A **noticeboard** (Metabase) shows charts made from the photocopy.
6. An **alarm bell** (alert emails) rings when something goes wrong.

There are no real shops, so a small program ([data_generator/](data_generator/)) makes realistic fake
sales files, with mistakes added on purpose to prove that the checks work.

```mermaid
flowchart LR
    G[Fake sales files] -->|arrive| M[MinIO<br/>mailroom]
    M -->|checked and cleaned| A[Airflow<br/>the clerk]
    A -->|alarm| P[Mailpit<br/>alert emails]
    A -->|clean data saved| DB[(PostgreSQL<br/>filing cabinet)]
    DB -->|live copy| R[(Replica<br/>photocopy)]
    R -->|read| MB[Metabase<br/>dashboards]
```

| Part | Files |
|---|---|
| Fake data maker | [generate_sales.py](data_generator/generate_sales.py), [catalog.py](data_generator/catalog.py), [orders.py](data_generator/orders.py), [mistakes.py](data_generator/mistakes.py), [output.py](data_generator/output.py) |
| Airflow set-up | [Dockerfile](config/airflow/Dockerfile), [requirements.txt](config/airflow/requirements.txt) |
| Database set-up | [01-create-databases.sh](config/postgres/meta-init/01-create-databases.sh), [01-init-warehouse.sh](config/postgres/warehouse-init/01-init-warehouse.sh), [entrypoint.sh](config/postgres/replica/entrypoint.sh) (the copy) |
| Dashboard set-up | [setup_metabase.py](config/metabase/setup_metabase.py), [metabase_api.py](config/metabase/metabase_api.py), [sales_questions.py](config/metabase/sales_questions.py), [health_questions.py](config/metabase/health_questions.py) |

## 3. The automatic steps (pipelines)

Airflow runs four pipelines. Each pipeline is a list of steps that runs on its own timer.

| Pipeline | When it runs | What it does, in plain words |
|---|---|---|
| [sales_ingest](dags/sales_ingest_dag.py) | every 5 minutes | Looks for new files, cleans them, and puts the clean result in a waiting area (the outbox) |
| [sales_load](dags/sales_load_dag.py) | straight after the first one | Checks each clean batch, then saves it in the database or holds it back if it is badly wrong |
| [platform_health](dags/platform_health_dag.py) | every 2 minutes | Checks that every part is working, and sends one email if something changed |
| [daily_report](dags/daily_report_dag.py) | every morning at 08:00 Juba time | Emails a summary of yesterday |

A new file is usually picked up within 2 minutes, and never more than about 5.

All four pipelines running in Airflow (green circles mean the runs succeeded):

![Airflow pipelines list](docs/images/airflow_dags.png)

The helper code that all four pipelines share is in [dags/common/](dags/common/), one file per job:
settings ([config.py](dags/common/config.py)), files ([storage.py](dags/common/storage.py)),
cleaning ([cleaning.py](dags/common/cleaning.py)), bookmarks ([watermarks.py](dags/common/watermarks.py)),
data checks ([checks.py](dags/common/checks.py)), database ([database.py](dags/common/database.py),
[loading.py](dags/common/loading.py)), health checks ([health.py](dags/common/health.py),
[health_minio.py](dags/common/health_minio.py), [health_database.py](dags/common/health_database.py))
and emails ([alerts.py](dags/common/alerts.py)).

## 4. How the platform stays reliable

| What could go wrong | What the platform does | Where |
|---|---|---|
| The same file is sent twice | Every file has a fingerprint. A file already saved is skipped, and a repeated order updates the old one instead of making a copy | [loading.py](dags/common/loading.py) |
| Work stops halfway | Bookmarks (watermarks) remember how far the work got. A file that failed is tried again, never skipped | [watermarks.py](dags/common/watermarks.py) |
| The database is switched off | Clean data waits safely in the outbox. The platform keeps trying to connect, then saves everything by itself when the database is back | [database.py](dags/common/database.py), [storage.py](dags/common/storage.py) |
| A file contains bad data | Checks look for broken rows, strange prices, too many late orders and missing columns. Small problems are recorded as warnings; serious ones stop the file from being saved | [checks.py](dags/common/checks.py) |
| A problem builds up slowly | Health checks warn early, for example when data has waited half of its 30-minute limit, or when the disk will be full in under 14 days | [health_minio.py](dags/common/health_minio.py), [health_database.py](dags/common/health_database.py) |
| Heavy charts slow down saving | Dashboards read a live copy of the database with a read-only login; only the pipeline writes to the main database | [01-init-warehouse.sh](config/postgres/warehouse-init/01-init-warehouse.sh), [entrypoint.sh](config/postgres/replica/entrypoint.sh) |

## 5. Dashboards

Two dashboards (22 charts) are built automatically. Both read from the copy of the database. Open
them at http://localhost:3000 under **Our analytics**.

### Sales Performance: how the business is doing

The test data showed **478.3k in revenue** from **3,441 completed orders** by **375 customers**. An
average order was **$139.01**, and **12.49%** of orders were cancelled or refunded. The jump at the
end of the daily revenue line is caused by the test data: 90 days of history spread thinly, then a
full day of orders added at once. Charts are defined in
[sales_questions.py](config/metabase/sales_questions.py).

The headline numbers and revenue per day:

![Sales headline numbers and daily revenue](docs/images/sales_kpis.png)

Which product types and which sales channels (shop, website, app, marketplace) bring the most money:

![Revenue by category and by channel](docs/images/sales_category_channel.png)

Which countries and which products sell the most:

![Revenue by country and top 10 products](docs/images/sales_country_products.png)

Revenue per month, and the list of files the pipeline has processed:

![Monthly revenue and pipeline runs](docs/images/sales_monthly_runs.png)

### Platform Health: is the platform working?

All **16 health checks** were "ok". After the bad-data tests, the dashboard showed two warnings
(files saved but flagged) and one critical problem (a file held back). Charts are defined in
[health_questions.py](config/metabase/health_questions.py).

The latest result of every health check:

![Platform status](docs/images/health_status.png)

Data problems per day (yellow = warning, purple = critical), and orders that arrived late:

![Data problems per day and late orders](docs/images/health_anomalies.png)

The most recent data problems, with the file each came from:

![Recent data problems](docs/images/health_recent_anomalies.png)

How fast the database answers, and how close the data came to being too old:

![Database speed and data freshness](docs/images/health_latency.png)

## 6. Alert emails

Alerts go to Mailpit (http://localhost:8025), a test mailbox inside the platform, so no real email
account is used. Each health check sends **one** email listing every new problem, and one more when
the problems are fixed. The same alert is not repeated for 30 minutes. The code is in
[alerts.py](dags/common/alerts.py).

| When | Level |
|---|---|
| A bad file is held back | CRITICAL |
| A health check finds problems (database off, copy falling behind, data waiting too long) | CRITICAL or WARNING |
| The problems are fixed | RESOLVED |
| A step of a pipeline fails | WARNING, or CRITICAL when the database is the cause |
| Every morning at 08:00 Juba time | daily summary |

The email sent when a test file with **80.4% broken rows** was held back:

![Email: bad data held back](docs/images/alert_quarantine.png)

The morning summary email:

![Daily summary email](docs/images/alert_daily_summary.png)

## 7. How I proved it works

I ran these tests on the running platform:

| Test | What happened |
|---|---|
| Start from empty and send 5 files (4,500 records) | 4,221 records saved, 287 broken records set aside, each file saved once |
| Count again 10 minutes later, with no new files | Same numbers: nothing was saved twice |
| Send a file where 8% of prices are 10 times too high | Saved, and flagged as a warning |
| Send a file where 80.4% of records are broken | Held back, and a CRITICAL email was sent |
| Switch the database off, then on again | One email when it went off, one when it came back, and no data lost |

The code also has **57 small automatic tests** (each checks one piece) and **13 large tests** (each
runs the whole platform, including switching the database off). They run on every upload to GitHub.

| Tests | Files |
|---|---|
| Small tests | [test_cleaning.py](tests/unit/test_cleaning.py), [test_checks.py](tests/unit/test_checks.py), [test_watermarks.py](tests/unit/test_watermarks.py), [test_generator.py](tests/unit/test_generator.py), [test_database_health_alerts.py](tests/unit/test_database_health_alerts.py), [test_dag_integrity.py](tests/unit/test_dag_integrity.py) |
| Large tests | [test_data_flow.py](tests/integration/test_data_flow.py), [test_outage.py](tests/integration/test_outage.py), [helpers.py](tests/integration/helpers.py) |
| Test settings | [conftest.py](tests/conftest.py), [requirements.txt](tests/requirements.txt), [pyproject.toml](pyproject.toml) |
| Automatic checks on GitHub | [ci.yml](.github/workflows/ci.yml), [cd.yml](.github/workflows/cd.yml) |

## 8. Automatic checks and delivery (CI/CD)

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

**The first run.** The first upload with the CI/CD file (then one file called `main.yml`, later split into `ci.yml` and `cd.yml`) failed after 26 seconds. Lint (step 1) found a
real problem, Unit tests (step 2) passed, and the later steps did not start, which is exactly how the
chain is meant to protect the project:

![First CI/CD run on GitHub: Lint failed, Unit tests passed](docs/images/ci_first_run.png)

The cause: the platform now refuses to start without a secret key for Airflow
(`AIRFLOW_FERNET_KEY`), and the Lint step checked [docker-compose.yml](docker-compose.yml) without
making one. The fix adds two lines to the Lint step (now in [ci.yml](.github/workflows/ci.yml)) so it makes a key first,
just like the full platform test already did.

**Getting CI to pass.** After that fix, four more runs failed before the fifth one passed. Each
failure stopped at a different, later place, which showed the fixes were working one by one:

![CI run history: runs 1 to 4 failed, run 5 passed](docs/images/ci_run_history.png)

| Run | Where it stopped | Why it failed | How I fixed it |
|---|---|---|---|
| CI #1 | Full platform test, at the start | The start-up scripts were saved from Windows without the "this file can be run" mark, so Linux refused to run them | Marked the scripts as runnable in Git ([scripts/wait_for_stack.sh](scripts/wait_for_stack.sh) and [config/postgres/](config/postgres/)) |
| CI #2 | Full platform test, Airflow setup (`airflow-init`) | Airflow's one-time setup job stopped with an error | First guess: the databases said "ready" too early, so their health checks were made stricter in [docker-compose.yml](docker-compose.yml). That was a good change but not the cause |
| CI #3 | Same place | The real cause: GitHub's machine runs programs as a different user number than my PC. The setup job skipped Airflow's own start script, which is the part that prepares an unknown user, so Airflow could not be found | The setup job now goes through Airflow's own start script ([docker-compose.yml](docker-compose.yml), service `airflow-init`) |
| CI #4 | Full platform test, test 6 of 10 | The platform worked: 9 of the 10 checks passed. Test 6 looked for the daily totals a few seconds too early, because GitHub's machine is slower than my PC | Test 6 now waits until the daily totals are ready ([tests/integration/test_data_flow.py](tests/integration/test_data_flow.py)) |
| CI #5 | Nowhere: **all steps passed** in 6 minutes 31 seconds | | |

![CI run 5: Lint, Unit tests, the 3 builds and the full platform test all passed](docs/images/ci_passing_run.png)

What this taught me: a project that works on my own computer can still fail on another one. The
differences here were the file marks from Windows, the user number, and the speed of the machine.
That is exactly why CI runs every check on a clean machine after every upload.

**CD runs too.** At first CD never started: it waited for CI to pass on the `main` branch, and
GitHub only listens for that kind of start signal when the file is on `main`. Now the last job of
[ci.yml](.github/workflows/ci.yml) starts [cd.yml](.github/workflows/cd.yml) directly. In run 7,
after every check passed, CD published the 3 images (Publish airflow, data-generator and
metabase-setup) and the Deploy step finished with the warning that no test server is set up yet:

![CI run 7: all checks passed, then CD published the 3 images and ran the Deploy step](docs/images/cd_first_run.png)

## 9. Problems I found and fixed

| Problem | Why it happened | How I fixed it |
|---|---|---|
| A warning email every 5 minutes | When no new files arrived, one step in [sales_ingest_dag.py](dags/sales_ingest_dag.py) crashed instead of doing nothing | The step now simply skips when there is nothing new |
| Too many alert emails | Every check sent its own email, and some problems were reported twice | One email per health check ([platform_health_dag.py](dags/platform_health_dag.py)); the repeated check was removed |
| The dashboard tool would not start | A known bug in Metabase v0.50.20 | Switched to the fixed version v0.50.20.3 in [docker-compose.yml](docker-compose.yml) |
| The file storage tool could not be downloaded | MinIO stopped sharing its ready-made images in 2026 | Switched to Silo, a free copy of MinIO |
| The first CI/CD run failed at Lint | The new required Airflow key was missing in the Lint step's settings | Lint now makes a key before checking [docker-compose.yml](docker-compose.yml) |
| CI: Linux refused to run the start-up scripts | Files saved on Windows lose the "can be run" mark | Marked them as runnable in Git |
| CI: Airflow setup failed on GitHub | GitHub runs programs as a different user, and the setup job skipped the step that handles that | The setup job uses Airflow's own start script ([docker-compose.yml](docker-compose.yml)) |
| CD never started | CD waited for CI on `main`, but its file is only on this lab's branch | [ci.yml](.github/workflows/ci.yml) now starts [cd.yml](.github/workflows/cd.yml) after all checks pass |
| CI: one test failed on GitHub only | The test checked the daily totals before they were ready on the slower machine | The test now waits for them ([test_data_flow.py](tests/integration/test_data_flow.py)) |
| A personal email address in alerts and screenshots | Gmail was used for the first tests | Switched to the Mailpit test mailbox and covered the address in the screenshots |

The alerts found the first problem on their own. These came from the early Gmail test (the address
is covered). Each failed run sent a warning:

![Warning email: a step failed](docs/images/alert_task_failed_warning.png)

Then a critical email reported too many failures in one hour:

![Critical email: 12 failures in the last hour](docs/images/alert_failed_tasks_critical.png)

The first test email, before the switch to Mailpit:

![First test email](docs/images/email_test.png)

## 10. Words used in this report

| Word | Meaning |
|---|---|
| **Data platform** | A set of programs that collect, clean, store and show data automatically |
| **Pipeline** | A chain of automatic steps that moves data from where it arrives to where it is used |
| **DAG** | Airflow's name for one pipeline |
| **CSV file** | A simple table saved as text, like a spreadsheet |
| **Database** | A program that stores tables and answers questions about them quickly |
| **Replica (copy)** | A live copy of the database, kept up to date every second, used only for reading |
| **Dashboard** | A page of charts that updates itself |
| **Watermark (bookmark)** | A note of how far the work got, so nothing is missed or done twice |
| **Idempotent** | Doing the same thing twice gives the same result as doing it once |
| **Anomaly** | Data that looks wrong or unusual |
| **Quarantine** | Setting a bad file aside instead of saving it |
| **Outbox** | A waiting area for clean data, used while the database is busy or off |
| **Docker / container** | A way to pack a program with everything it needs, so it runs the same anywhere |
| **CI/CD** | Automatic checks that run every time the code is uploaded |
| **Revenue** | Money from completed sales |

## 11. Project structure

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

## 12. Next improvements

The next steps for CI/CD, in order:

- **Add a test server for step 6.** Step 6 needs a real server and four secrets in GitHub
  (`TEST_HOST`, `TEST_USER`, `TEST_SSH_KEY`, `TEST_ENV_FILE`). Until then it is skipped with a warning.
- **Make CI faster.** Save the built images between runs so each run takes less than 6 minutes.

Other improvements:

- **Faster pickup:** start the pipeline the moment a file arrives, instead of every 5 minutes.
- **Second chance for held-back files:** a simple way to load a quarantined file once someone
  has checked it.
- **Tidier reporting tables:** use a tool called dbt to manage and test the reporting tables.
- **Clearer morning email:** separate "files processed that day" from "orders made that day".
- **Newer versions:** move to Airflow 3 and a newer Metabase, each as its own project.
- **Real email:** use a mail account made for the platform, never a personal one.
