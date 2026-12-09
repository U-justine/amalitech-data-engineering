# All the settings of the project in one place.

import os


# Read a setting from the environment, or use the default value.
def env(name, default=""):
    return os.environ.get(name, default)


# MinIO (file storage)
MINIO_ENDPOINT = env("MINIO_ENDPOINT", "http://minio:9000")
MINIO_USER = env("MINIO_ROOT_USER", "minioadmin")
MINIO_PASSWORD = env("MINIO_ROOT_PASSWORD")
BUCKET = env("MINIO_BUCKET", "raw-data")

# Folders inside the bucket. A file moves through them step by step.
INCOMING = env("MINIO_RAW_PREFIX", "incoming/")  # new raw files arrive here
PROCESSED = env("MINIO_PROCESSED_PREFIX", "processed/")  # raw files after cleaning
REJECTED = env("MINIO_REJECTED_PREFIX", "rejected/")  # bad rows and bad files
OUTBOX = "staging/outbox/"  # clean data waiting for the database
LOADED = "staging/loaded/"  # clean data already saved in the database
QUARANTINE = "staging/quarantine/"  # clean data we refused to load (too many problems)

# Small files the pipeline uses to remember things
INGEST_WATERMARK_FILE = "_state/ingest_watermark.json"
ALERT_STATE_FILE = "_state/alert_state.json"
HEALTH_FILE = "monitoring/health/latest.json"
ALERTS_FOLDER = "monitoring/alerts/"

# Database
DB_NAME = env("WAREHOUSE_DB_NAME", "warehouse")
DB_USER = env("WAREHOUSE_DB_USER", "warehouse")
DB_PASSWORD = env("WAREHOUSE_DB_PASSWORD")
PRIMARY_HOST = env("WAREHOUSE_PRIMARY_HOST", "warehouse-primary")  # we write here
PRIMARY_PORT = int(env("WAREHOUSE_PRIMARY_PORT", "5432"))
REPLICA_HOST = env("WAREHOUSE_REPLICA_HOST", "warehouse-replica")  # we read here
REPLICA_PORT = int(env("WAREHOUSE_REPLICA_PORT", "5432"))

# Pipeline
LATE_ARRIVAL_HOURS = int(env("LATE_ARRIVAL_HOURS", "48"))  # older orders count as "late"
WATERMARK_OVERLAP_MINUTES = int(env("INGEST_WATERMARK_OVERLAP_MINUTES", "10"))
QUARANTINE_CRITICAL = env("ANOMALY_BLOCK_ON_CRITICAL", "true").lower() == "true"

# Data checks (limits for "warning" and "critical")
REJECT_WARNING = 0.10  # 10% of rows are invalid
REJECT_CRITICAL = 0.30  # 30% of rows are invalid
LATE_WARNING = 0.10  # 10% of orders are late
LATE_CRITICAL = 0.50  # 50% of orders are late
DUPLICATE_WARNING = 0.10  # 10% of rows are duplicates
PRICE_FACTOR = 3.0  # a price 3 times higher or lower than normal is strange
PRICE_CRITICAL_SHARE = 0.20  # 20% strange prices is critical
EMPTY_FIELD_WARNING = 0.20  # a column is 20% empty
UNUSUAL_SCORE = 3.5  # how far from normal a number must be to look unusual

# Health monitor
FRESHNESS_SLA_MINUTES = float(env("FRESHNESS_SLA_MINUTES", "30"))  # data must arrive within 30 min
DISK_LIMIT_GB = float(env("WAREHOUSE_DISK_LIMIT_GB", "20"))

# Email alerts
SMTP_HOST = env("SMTP_HOST")  # for example smtp.gmail.com
SMTP_PORT = int(env("SMTP_PORT", "587"))
SMTP_USE_TLS = env("SMTP_USE_TLS", "true").lower() == "true"
SMTP_USER = env("SMTP_USER")
SMTP_PASSWORD = env("SMTP_PASSWORD")
EMAIL_FROM = env("EMAIL_FROM") or SMTP_USER
EMAIL_TO = [address.strip() for address in env("EMAIL_TO").split(",") if address.strip()]
ALERT_COOLDOWN_MINUTES = int(env("ALERT_COOLDOWN_MINUTES", "30"))  # do not repeat an alert sooner
