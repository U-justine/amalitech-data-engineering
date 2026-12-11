# Builds the Metabase dashboards automatically, using the Metabase API.

import argparse
import os
import sys

from health_questions import HEALTH_QUESTIONS
from metabase_api import (
    api,
    connect_database,
    login,
    run_question,
    save_dashboard,
    save_question,
    wait_until_ready,
)
from sales_questions import SALES_QUESTIONS

SALES_DESC = "KPIs and trends for sales data loaded by the sales_ingest / sales_load DAGs."
HEALTH_DESC = "Freshness, backlog, replication, data problems and health history."

# The two dashboards: name -> (description, questions)
DASHBOARDS = {
    "Sales Performance": (SALES_DESC, SALES_QUESTIONS),
    "Platform Health": (HEALTH_DESC, HEALTH_QUESTIONS),
}

# With --verify, these questions must return a real (non-empty, non-zero) value
VERIFY_NON_EMPTY = ["Total Revenue", "Completed Orders", "Daily Revenue (last 90 days)"]


# Run every question. Returns the names of the important questions that came back empty.
def verify(question_ids):
    empty = []
    for name, question_id in question_ids.items():
        rows = run_question(question_id)
        print(f"  OK {name}: {len(rows)} row(s)")
        if name in VERIFY_NON_EMPTY and (not rows or not rows[0] or not rows[0][-1]):
            empty.append(name)
    return empty


# Do all the steps: wait, log in, connect the database, build the dashboards, verify.
def main():
    parser = argparse.ArgumentParser(description="Build the Metabase dashboards.")
    parser.add_argument(
        "--verify", action="store_true", help="run every question and check the main numbers"
    )
    args = parser.parse_args()

    wait_until_ready()
    login(os.environ["METABASE_ADMIN_EMAIL"], os.environ["METABASE_ADMIN_PASSWORD"])

    database_id = connect_database(
        {
            "host": os.environ.get("WAREHOUSE_HOST", "warehouse-replica"),
            "port": int(os.environ.get("WAREHOUSE_PORT", "5432")),
            "dbname": os.environ["WAREHOUSE_DB_NAME"],
            "user": os.environ.get("ANALYST_DB_USER", "analyst"),
            "password": os.environ["ANALYST_DB_PASSWORD"],
            "ssl": False,
            "schema-filters-type": "inclusion",
            "schema-filters-patterns": "analytics",  # only show our tables
        }
    )
    api("POST", f"/database/{database_id}/sync_schema")

    public_url = os.environ.get("METABASE_PUBLIC_URL", "http://localhost:3000")
    all_question_ids = {}
    for title, (description, questions) in DASHBOARDS.items():
        question_ids = {}
        for name, (chart_type, sql, settings, _) in questions.items():
            question_ids[name] = save_question(database_id, name, chart_type, sql, settings)
        all_question_ids.update(question_ids)
        dashboard_id = save_dashboard(title, description, questions, question_ids)
        print(
            f"Dashboard '{title}' ready ({len(question_ids)} questions): "
            f"{public_url}/dashboard/{dashboard_id}"
        )

    if args.verify:
        empty = verify(all_question_ids)
        if empty:
            print(f"Metabase verification FAILED - empty results for: {empty}", file=sys.stderr)
            return 1
        print("Metabase verification passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
