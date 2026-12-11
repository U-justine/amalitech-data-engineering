#!/usr/bin/env bash
# Waits until every service says "healthy" (using the healthchecks in docker-compose.yml).
# Usage: ./scripts/wait_for_stack.sh [seconds to wait, default 600]
set -euo pipefail

TIMEOUT="${1:-600}"
SERVICES=(mdp-postgres-meta mdp-warehouse-primary mdp-warehouse-replica mdp-minio
          mdp-airflow-webserver mdp-airflow-scheduler mdp-metabase)
deadline=$((SECONDS + TIMEOUT))

# Show the state of airflow-init. It is a one-time job, so it must finish with exit code 0.
init_status() { docker inspect -f '{{.State.Status}} {{.State.ExitCode}}' mdp-airflow-init 2>/dev/null || echo "missing"; }

while (( SECONDS < deadline )); do
  pending=()
  for c in "${SERVICES[@]}"; do
    status=$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$c" 2>/dev/null || echo "missing")
    [[ "$status" == "healthy" ]] || pending+=("$c=$status")
  done

  init=$(init_status)
  if [[ "$init" == exited\ * && "$init" != "exited 0" ]]; then
    echo "airflow-init failed ($init)"; docker logs mdp-airflow-init | tail -50; exit 1
  fi

  if (( ${#pending[@]} == 0 )); then
    echo "All services healthy after ${SECONDS}s"
    exit 0
  fi
  echo "[${SECONDS}s] waiting for: ${pending[*]}"
  sleep 10
done

echo "Timed out after ${TIMEOUT}s"; docker compose ps -a; exit 1
