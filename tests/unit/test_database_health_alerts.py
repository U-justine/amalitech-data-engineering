import psycopg2
import pytest

from common import alerts, config, database, health

# Database


# When the database is down, connect() tries 3 times and then gives up.
def test_retries_then_gives_up(monkeypatch):
    calls = []

    # A fake connect that always fails.
    def always_down(**kwargs):
        calls.append(1)
        raise psycopg2.OperationalError("connection refused")

    monkeypatch.setattr(database.psycopg2, "connect", always_down)
    monkeypatch.setattr(database.time, "sleep", lambda s: None)
    with pytest.raises(database.DatabaseDown):
        database.connect("write", attempts=3)
    assert len(calls) == 3


# When the database is down for a moment, connect() works on a later try.
def test_recovers_after_a_blip(monkeypatch):
    calls = []

    # A fake connect that fails twice, then works.
    def flaky(**kwargs):
        calls.append(1)
        if len(calls) < 3:
            raise psycopg2.OperationalError("server closed the connection")
        return "connection"

    monkeypatch.setattr(database.psycopg2, "connect", flaky)
    monkeypatch.setattr(database.time, "sleep", lambda s: None)
    assert database.connect("write", attempts=4) == "connection"


# When the replica is down, reading uses the primary.
def test_reads_fall_back_to_primary(monkeypatch):
    # A fake connect where only the replica is down.
    def connect(role="write", attempts=4):
        if role == "read":
            raise database.DatabaseDown("replica down")
        return "primary"

    monkeypatch.setattr(database, "connect", connect)
    assert database.connect_for_reading() == "primary"


# ping() says 'down' quickly when nothing is listening.
def test_ping_reports_down_quickly(monkeypatch):
    monkeypatch.setattr(config, "PRIMARY_HOST", "127.0.0.1")
    monkeypatch.setattr(config, "PRIMARY_PORT", 1)
    up, ms, error = database.ping("write")
    assert not up and ms is None and error


# Health


# grade() gives ok, warning or critical for growing numbers.
@pytest.mark.parametrize("value, expected", [(10, "ok"), (70, "warning"), (95, "critical")])
def test_grade_higher_is_worse(value, expected):
    assert health.grade(value, 70, 90) == expected


# grade() also works when a smaller number is worse (days left).
def test_grade_lower_is_worse():
    assert health.grade(30, 14, 3, lower_is_worse=True) == "ok"
    assert health.grade(10, 14, 3, lower_is_worse=True) == "warning"
    assert health.grade(2, 14, 3, lower_is_worse=True) == "critical"


# overall() returns the worst status.
def test_overall_is_the_worst():
    results = [health.result("a", "ok", ""), health.result("b", "warning", "")]
    assert health.overall(results) == "warning"
    assert health.overall([]) == "ok"


# Email


# A fake mail server that keeps every email it is given, and a fake MinIO in memory.
@pytest.fixture
def fake_email(monkeypatch):
    sent = []

    class FakeSMTP:
        def __init__(self, host, port, timeout=None):
            self.host = host

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def starttls(self):
            pass

        def login(self, user, password):
            pass

        def send_message(self, message):
            sent.append(message)

    monkeypatch.setattr(alerts.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(config, "SMTP_HOST", "smtp.example.com")
    monkeypatch.setattr(config, "SMTP_USER", "platform@example.com")
    monkeypatch.setattr(config, "EMAIL_FROM", "platform@example.com")
    monkeypatch.setattr(config, "EMAIL_TO", ["team@example.com", "me@example.com"])

    files = {}
    monkeypatch.setattr(
        alerts.storage, "read_json", lambda key, default=None: files.get(key, default)
    )
    monkeypatch.setattr(
        alerts.storage, "write_json", lambda key, data: files.__setitem__(key, data)
    )
    return sent, files


# An alert is emailed once, not repeated, and then resolved.
def test_alert_is_sent_once_then_resolved(fake_email):
    sent, files = fake_email
    assert alerts.send_alert("health:db", "critical", "Database DOWN", "connection refused")
    assert not alerts.send_alert("health:db", "critical", "Database DOWN")  # not repeated
    assert alerts.send_alert("health:db", "warning", "Database slow")  # new level: sent
    assert alerts.send_resolved("health:db", "Database back")
    assert not alerts.send_resolved("health:db", "Database back")  # nothing open any more

    assert len(sent) == 3
    assert sent[0]["Subject"] == "[CRITICAL] Mini Data Platform: Database DOWN"
    assert sent[0]["To"] == "team@example.com, me@example.com"
    assert "connection refused" in sent[0].get_content()
    assert sent[2]["Subject"].startswith("[RESOLVED]")
    assert any(key.startswith(config.ALERTS_FOLDER) for key in files)  # copies kept in MinIO


# If the mail server fails, sending just returns False (the pipeline keeps going).
def test_email_failure_never_breaks_the_pipeline(fake_email, monkeypatch):
    def broken_server(*args, **kwargs):
        raise OSError("mail server unreachable")

    monkeypatch.setattr(alerts.smtplib, "SMTP", broken_server)
    assert alerts.send_message("hello", "body") is False


# Without email settings, nothing is emailed (alerts still go to the log and MinIO).
def test_no_email_settings_means_no_email(fake_email, monkeypatch):
    sent, _ = fake_email
    monkeypatch.setattr(config, "SMTP_HOST", "")
    assert alerts.send_message("hello", "body") is False
    assert sent == []


# A failed Airflow task sends a critical alert email with the task name.
def test_task_failed_callback(fake_email):
    sent, _ = fake_email

    # A pretend Airflow task.
    class FakeTask:
        dag_id, task_id, try_number, log_url = "sales_load", "load_batches", 2, "http://airflow/log"

    alerts.task_failed(
        {"task_instance": FakeTask(), "exception": "DatabaseDown: write database unreachable"}
    )
    assert (
        sent[0]["Subject"]
        == "[CRITICAL] Mini Data Platform: Airflow task failed: sales_load -> load_batches (try 2)"
    )
    assert "http://airflow/log" in sent[0].get_content()


# A health check with several problems sends ONE email, and "fixed" problems close the alert.
def test_health_summary_is_one_email(fake_email):
    sent_emails, _ = fake_email
    db_down = {"name": "warehouse_primary", "status": "critical", "message": "primary DOWN"}
    slow = {"name": "connections_pct", "status": "warning", "message": "75% of connections"}
    assert alerts.send_health_summary([db_down, slow], [])
    assert len(sent_emails) == 1
    assert sent_emails[0]["Subject"].startswith("[CRITICAL]")
    assert "primary DOWN" in sent_emails[0].get_content()

    # Within the cooldown the same problem is not due again
    assert not alerts.is_due("health:warehouse_primary", "critical")

    db_up = {"name": "warehouse_primary", "status": "ok", "message": "primary up"}
    assert alerts.send_health_summary([], [db_up])
    assert sent_emails[-1]["Subject"].startswith("[RESOLVED]")
    assert "health:warehouse_primary" not in alerts.open_alerts("health:")
