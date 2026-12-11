.DEFAULT_GOAL := help
COMPOSE := docker compose
GEN := $(COMPOSE) --profile generator run --rm data-generator

.PHONY: help env up down clean logs ps seed-history generate anomaly dashboard trigger health report \
        db-down db-up replica-down replica-up test-unit test-e2e test-chaos lint

help:  ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

env:  ## Create .env from the template (if missing)
	@test -f .env || (cp .env.example .env && echo "AIRFLOW_UID=$$(id -u)" >> .env && echo "Created .env")

up: env  ## Build and start the platform, wait until healthy
	$(COMPOSE) up -d --build
	./scripts/wait_for_stack.sh 600

down:  ## Stop the platform (keeps data volumes)
	$(COMPOSE) down

clean:  ## Stop the platform AND delete all data volumes
	$(COMPOSE) down -v --remove-orphans

logs:  ## Follow logs of all services
	$(COMPOSE) logs -f --tail=100

ps:  ## Show service status
	$(COMPOSE) ps -a

# Data
seed-history:  ## Backfill ~90 days of history (no late-arrival flags)
	$(GEN) --backfill --files 6 --rows 1500

generate:  ## Upload live-feed CSVs to MinIO (FILES=3 ROWS=500)
	$(GEN) --files $(or $(FILES),3) --rows $(or $(ROWS),500)

anomaly:  ## Inject an anomaly: make anomaly TYPE=price_spike|bad_batch|late_burst|schema_drift
	$(GEN) --files 1 --rows 500 --anomaly $(or $(TYPE),bad_batch)

dashboard:  ## Build the Sales Performance + Platform Health dashboards in Metabase
	$(COMPOSE) --profile setup run --rm metabase-setup

trigger:  ## Run ingest now (load follows automatically) instead of waiting for the schedule
	$(COMPOSE) exec airflow-scheduler airflow dags trigger sales_ingest

health:  ## Print the latest health check results
	$(COMPOSE) exec airflow-scheduler python -c "import sys; sys.path.insert(0, '/opt/airflow/dags'); \
	from common import config, storage; snap = storage.read_json(config.HEALTH_FILE, {}); \
	print(snap.get('status'), snap.get('checked_at')); \
	[print(f\"  {c['status']:8} {c['name']:30} {c['message']}\") for c in snap.get('checks', [])]"

report:  ## Send the daily email summary now
	$(COMPOSE) exec airflow-scheduler airflow dags trigger daily_report

# Chaos
db-down:  ## Simulate a warehouse outage (stop the primary)
	$(COMPOSE) stop warehouse-primary

db-up:  ## End the outage; the load DAG drains the backlog
	$(COMPOSE) start warehouse-primary

replica-down:  ## Stop the read replica (dashboards go down, pipeline keeps loading)
	$(COMPOSE) stop warehouse-replica

replica-up:  ## Start the read replica (it catches up from WAL automatically)
	$(COMPOSE) start warehouse-replica

# Test
test-unit:  ## Run unit tests locally
	pytest tests/unit -v

test-e2e:  ## End-to-end data-flow tests against the running stack
	RUN_INTEGRATION=1 pytest tests/integration -v -m "not metabase and not outage"
	$(COMPOSE) --profile setup run --rm metabase-setup --verify
	RUN_INTEGRATION=1 pytest tests/integration -v -m metabase

test-chaos:  ## Outage test: stops the primary, checks buffering + recovery
	RUN_INTEGRATION=1 pytest tests/integration -v -m outage

lint:  ## Lint Python code
	ruff check . && ruff format --check .
