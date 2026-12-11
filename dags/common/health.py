# Health checks: find problems BEFORE they become real outages.

from datetime import datetime, timezone

from common import config, storage

OK = "ok"
WARNING = "warning"
CRITICAL = "critical"
STATUS_ORDER = [OK, WARNING, CRITICAL]


# Make one check result.
def result(name, status, message, value=None, details=None):
    return {
        "name": name,
        "status": status,
        "message": message,
        "value": value,
        "details": details or {},
    }


# Give a number a status: ok, warning or critical.
def grade(value, warning_at, critical_at=None, lower_is_worse=False):
    def reached(limit):
        if limit is None:
            return False
        if lower_is_worse:
            return value <= limit
        return value >= limit

    if reached(critical_at):
        return CRITICAL
    if reached(warning_at):
        return WARNING
    return OK


# The worst status in a list of results.
def overall(results):
    return max((r["status"] for r in results), key=STATUS_ORDER.index, default=OK)


# How many minutes ago a time was.
def minutes_ago(iso_time):
    return (datetime.now(timezone.utc) - datetime.fromisoformat(iso_time)).total_seconds() / 60


# Print the latest health check results on the screen.
def print_latest():
    snapshot = storage.read_json(config.HEALTH_FILE, default={}) or {}
    print(
        "Status:",
        snapshot.get("status", "unknown"),
        "- checked at",
        snapshot.get("checked_at", "never"),
    )
    for check in snapshot.get("checks", []):
        print(f"  {check['status']:8} {check['name']:30} {check['message']}")
