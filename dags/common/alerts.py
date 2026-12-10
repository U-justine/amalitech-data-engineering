# Email alerts.

import hashlib
import logging
import smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

from common import config, storage

log = logging.getLogger(__name__)


# The current time in UTC.
def now():
    return datetime.now(timezone.utc)


# Keep a copy of a message in MinIO, so we have a record even without email.
def save_copy(subject, body, level, key):
    record = {"at": now().isoformat(), "level": level, "key": key, "text": f"{subject}\n{body}"}
    file_id = hashlib.sha1(f"{key}{record['at']}".encode(), usedforsecurity=False).hexdigest()[:8]
    storage.write_json(
        f"{config.ALERTS_FOLDER}{now():%Y-%m-%d}/{now():%H%M%S}_{file_id}.json", record
    )


# Send one email through the mail server set in .env.
def send_email(subject, body):
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = config.EMAIL_FROM
    message["To"] = ", ".join(config.EMAIL_TO)
    message.set_content(body)
    with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=15) as server:
        if config.SMTP_USE_TLS:
            server.starttls()  # encrypt the connection (needed by Gmail, Outlook...)
        if config.SMTP_USER:
            server.login(config.SMTP_USER, config.SMTP_PASSWORD)
        server.send_message(message)
    return True


# Send any message: write it to the log, keep a copy in MinIO, and email it.
def send_message(subject, body="", level="info", key="message"):
    log.info("[ALERT %s] %s", level.upper(), subject)
    try:
        save_copy(subject, body, level, key)
    except Exception as error:
        log.error("Could not save the alert in MinIO: %s", error)

    if not (config.SMTP_HOST and config.EMAIL_TO):
        return False
    try:
        return send_email(subject, body)
    except Exception as error:
        log.error("Email failed: %s", error)
        return False


# Build the email for an alert. Example subject: "[CRITICAL] Mini Data Platform: Database down"
def format_alert(level, title, details=""):
    subject = f"[{level.upper()}] Mini Data Platform: {title}"
    body = title + "\n\n"
    if details:
        body += str(details) + "\n\n"
    body += f"Time: {now():%Y-%m-%d %H:%M} UTC"
    return subject, body


# The list of open alerts is kept in MinIO (_state/alert_state.json).
def open_alert_list():
    return storage.read_json(config.ALERT_STATE_FILE, default={}) or {}


# Is it time to send this alert? Not if the same alert (same key and level) was sent recently.
def is_due(key, level, alerts=None):
    last = (alerts if alerts is not None else open_alert_list()).get(key)
    if not last or last["level"] != level:
        return True
    cooldown = timedelta(minutes=config.ALERT_COOLDOWN_MINUTES)
    return now() - datetime.fromisoformat(last["at"]) >= cooldown


# Send an alert, unless the same alert (same key and level) was sent recently.
def send_alert(key, level, title, details=""):
    alerts = open_alert_list()
    if not is_due(key, level, alerts):
        return False

    subject, body = format_alert(level, title, details)
    send_message(subject, body, level, key)
    alerts[key] = {"at": now().isoformat(), "level": level, "title": title}
    storage.write_json(config.ALERT_STATE_FILE, alerts)
    return True


# Send a "resolved" email for an open alert, and close it.
def send_resolved(key, title):
    alerts = open_alert_list()
    if key not in alerts:
        return False
    del alerts[key]
    storage.write_json(config.ALERT_STATE_FILE, alerts)
    subject, body = format_alert("resolved", title)
    send_message(subject, body, "resolved", key)
    return True


# Send ONE email for a whole health check: the new problems and the problems now fixed.
# problems and fixed are lists of check results ({"name", "status", "message"}).
def send_health_summary(problems, fixed):
    if not problems and not fixed:
        return False
    alerts = open_alert_list()

    lines = [f"- {p['status'].upper()}: {p['message']}" for p in problems]
    lines += [f"- FIXED: {f['name']} is back to normal ({f['message']})" for f in fixed]
    parts = []
    if problems:
        parts.append(f"{len(problems)} problem(s) found")
    if fixed:
        parts.append(f"{len(fixed)} fixed")

    if any(p["status"] == "critical" for p in problems):
        level = "critical"
    else:
        level = "warning" if problems else "resolved"
    subject, body = format_alert(level, "Health check: " + ", ".join(parts), "\n".join(lines))
    send_message(subject, body, level, "health")

    # Remember what is open, so the same problem is not emailed again too soon
    for p in problems:
        alerts[f"health:{p['name']}"] = {"at": now().isoformat(), "level": p["status"]}
    for f in fixed:
        alerts.pop(f"health:{f['name']}", None)
    storage.write_json(config.ALERT_STATE_FILE, alerts)
    return True


# The keys of the open alerts that start with a prefix, for example "health:".
def open_alerts(prefix):
    return [key for key in open_alert_list() if key.startswith(prefix)]


# Airflow calls this when a task fails. It emails the task name, the error and the log link.
def task_failed(context):
    try:
        task = context["task_instance"]
        error = str(context.get("exception", "unknown error"))
        level = "critical" if "database" in error.lower() else "warning"
        title = f"Airflow task failed: {task.dag_id} -> {task.task_id} (try {task.try_number})"
        send_alert(
            f"task:{task.dag_id}.{task.task_id}",
            level,
            title,
            f"{error[:400]}\n\nLog: {task.log_url}",
        )
    except Exception as error:
        log.error("Could not send the task-failed alert: %s", error)
