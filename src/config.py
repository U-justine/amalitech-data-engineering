"""Settings used by the whole project: paths, columns, limits and patterns."""
import re
from datetime import date
from pathlib import Path

# Paths are built from this file's location, so they work from any folder.
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_RAW = BASE_DIR / "data" / "raw"
DATA_PROCESSED = BASE_DIR / "data" / "processed"
REPORTS_DIR = BASE_DIR / "reports"
LOGS_DIR = BASE_DIR / "logs"

# Input and output CSV files.
RAW_FILE = DATA_RAW / "customers_raw.csv"
CLEANED_FILE = DATA_PROCESSED / "customers_cleaned.csv"
MASKED_FILE = DATA_PROCESSED / "customers_masked.csv"
REJECTED_FILE = DATA_PROCESSED / "customers_rejected.csv"

# Report filenames, keyed by short names used in the code.
REPORT_FILES = {
    "quality": "data_quality_report.txt",
    "pii": "pii_detection_report.txt",
    "validation": "validation_results.txt",
    "cleaning": "cleaning_log.txt",
    "masked_sample": "masked_sample.txt",
    "execution": "pipeline_execution_report.txt",
}

# Columns the raw CSV must have; the loader stops if any are missing.
EXPECTED_COLUMNS = [
    "customer_id", "first_name", "last_name", "email", "phone",
    "date_of_birth", "address", "income", "account_status", "created_date",
]

# Expected type per column; the profiler checks raw values against these.
EXPECTED_TYPES = {
    "customer_id": "integer",
    "first_name": "string",
    "last_name": "string",
    "email": "string",
    "phone": "string",
    "date_of_birth": "date",
    "address": "string",
    "income": "numeric",
    "account_status": "string",
    "created_date": "date",
}

# Allowed statuses (checked after trimming and lowercasing).
VALID_STATUSES = {"active", "inactive", "suspended"}

# Limits from the brief's validation table.
NAME_MIN_LEN, NAME_MAX_LEN = 2, 50
ADDRESS_MIN_LEN, ADDRESS_MAX_LEN = 10, 200
INCOME_MIN, INCOME_MAX = 0, 10_000_000
MAX_AGE_YEARS = 150

# Text that means "missing" even though the cell isn't blank.
PLACEHOLDER_VALUES = {"n/a", "na", "null", "none", "nan", "-"}

# Reference date for age and future-date checks: the day the data was extracted.
# Fixed (not today's date) so every run gives the same results.
RUN_DATE = date(2026, 12, 2)

# Validation patterns: the whole value must match.
EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}$")
PHONE_STANDARD_REGEX = re.compile(r"^\d{3}-\d{3}-\d{4}$")
ISO_DATE_REGEX = re.compile(r"^\d{4}-\d{2}-\d{2}$")
INTEGER_REGEX = re.compile(r"^\d+$")

# Letters (including accented ones like é), optionally joined by a space, ' or -
# (Mary Ann, O'Brien, Smith-Jones, José).
NAME_REGEX = re.compile(r"^[^\W\d_]+(?:[ '\-][^\W\d_]+)*$")

# Detection patterns: find PII anywhere in the text, in any common format.
EMAIL_SEARCH_REGEX = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
PHONE_SEARCH_REGEX = re.compile(r"(?:\+?1[-.\s]?)?\(?\b\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b")
ZIP_SEARCH_REGEX = re.compile(r"\b([A-Z]{2})\s+(\d{5})\b")

# Splits emails like john.doe123@... into first and last name.
EMAIL_NAME_PATTERN = re.compile(r"^([a-z]+)\.([a-z]+)\d*$")

# Date formats the cleaner accepts, tried in order (month-first before day-first).
DATE_INPUT_FORMATS = ["%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y", "%d-%m-%Y", "%B %d, %Y", "%b %d, %Y"]

# Income isn't in the brief's masking list but is sensitive, so it is banded.
# Set MASK_INCOME = False to keep exact amounts.
MASK_INCOME = True
INCOME_BANDS = [
    (0, 50_000, "<50k"),
    (50_000, 100_000, "50k-100k"),
    (100_000, 150_000, "100k-150k"),
    (150_000, 200_000, "150k-200k"),
    (200_000, float("inf"), "200k+"),
]
