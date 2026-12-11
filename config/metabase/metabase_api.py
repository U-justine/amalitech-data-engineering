# Small helpers that talk to the Metabase API.

import os
import time

import requests

DB_NAME = "Sales Warehouse (read replica)"

# Metabase address and a web session that remembers our login
METABASE_URL = os.environ.get("METABASE_URL", "http://localhost:3000").rstrip("/")
session = requests.Session()


# Call the Metabase API and return the answer. Stops with an error if Metabase says no.
def api(method, path, **options):
    response = session.request(method, f"{METABASE_URL}/api{path}", timeout=120, **options)
    if response.status_code >= 400:
        raise RuntimeError(f"{method} {path} -> {response.status_code}: {response.text[:500]}")
    if response.content:
        return response.json()
    return None


# Wait until Metabase has started (it can take a minute or two).
def wait_until_ready(timeout=600):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            answer = session.get(f"{METABASE_URL}/api/health", timeout=10).json()
            if answer.get("status") == "ok":
                return
        except (requests.RequestException, ValueError):
            pass
        print("Waiting for Metabase...", flush=True)
        time.sleep(5)
    raise TimeoutError("Metabase did not start in time")


# The first time: create the admin user. Every time: log in.
def login(email, password):
    properties = api("GET", "/session/properties")
    if not properties.get("has-user-setup"):
        print("Running first-time Metabase setup")
        api(
            "POST",
            "/setup",
            json={
                "token": properties["setup-token"],
                "user": {
                    "email": email,
                    "password": password,
                    "first_name": "Data",
                    "last_name": "Admin",
                    "site_name": "Mini Data Platform",
                },
                "prefs": {
                    "site_name": "Mini Data Platform",
                    "site_locale": "en",
                    "allow_tracking": False,
                },
            },
        )
    answer = api("POST", "/session", json={"username": email, "password": password})
    session.headers["X-Metabase-Session"] = answer["id"]


# Connect Metabase to our database (or update the connection if it exists). Returns its id.
def connect_database(details):
    databases = api("GET", "/database")
    if isinstance(databases, dict):
        databases = databases["data"]
    for database in databases:
        if database["name"] == DB_NAME:
            print(f"Database '{DB_NAME}' already connected (id={database['id']})")
            api("PUT", f"/database/{database['id']}", json={"details": details})
            return database["id"]
    database = api(
        "POST",
        "/database",
        json={"engine": "postgres", "name": DB_NAME, "details": details, "is_full_sync": True},
    )
    print(f"Connected database '{DB_NAME}' (id={database['id']})")
    return database["id"]


# Create a question (chart), or update it if one with the same name exists. Returns its id.
def save_question(database_id, name, chart_type, sql, settings):
    question = {
        "name": name,
        "display": chart_type,
        "dataset_query": {
            "type": "native",
            "database": database_id,
            "native": {"query": sql, "template-tags": {}},
        },
        "visualization_settings": settings,
        "collection_id": None,
    }
    for existing in api("GET", "/card", params={"f": "all"}):
        if existing["name"] == name and not existing.get("archived"):
            api("PUT", f"/card/{existing['id']}", json=question)
            return existing["id"]
    return api("POST", "/card", json=question)["id"]


# Create a dashboard (or reuse it) and place the questions on it. Returns its id.
def save_dashboard(title, description, questions, question_ids):
    dashboard_id = None
    for existing in api("GET", "/dashboard/"):
        if existing["name"] == title and not existing.get("archived"):
            dashboard_id = existing["id"]
    if dashboard_id is None:
        dashboard_id = api("POST", "/dashboard", json={"name": title, "description": description})[
            "id"
        ]

    # Where each question goes on the dashboard grid
    cards = []
    for number, (name, (_, _, _, (row, column, width, height))) in enumerate(
        questions.items(), start=1
    ):
        cards.append(
            {
                "id": -number,  # negative id = new card
                "card_id": question_ids[name],
                "row": row,
                "col": column,
                "size_x": width,
                "size_y": height,
                "series": [],
                "parameter_mappings": [],
                "visualization_settings": {},
            }
        )
    try:
        api(
            "PUT", f"/dashboard/{dashboard_id}", json={"dashcards": cards}
        )  # Metabase 0.47 and newer
    except RuntimeError:
        api("PUT", f"/dashboard/{dashboard_id}/cards", json={"cards": cards})  # older Metabase
    return dashboard_id


# Run a question and return its rows.
def run_question(question_id):
    answer = api("POST", f"/card/{question_id}/query")
    if answer.get("status") != "completed":
        raise RuntimeError(f"Question {question_id} failed: {answer.get('error')}")
    return answer["data"]["rows"]
