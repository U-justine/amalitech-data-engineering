"""Cleans the raw data: fixes what it can, blanks the rest and flags the row."""

from src.cleaner.address import fix_address
from src.cleaner.dates import fix_dates
from src.cleaner.emails import fix_emails
from src.cleaner.ids import fix_ids
from src.cleaner.income import fix_income
from src.cleaner.log import CleaningLog
from src.cleaner.names import fix_names
from src.cleaner.phones import fix_phones
from src.cleaner.rejected import rejected_rows
from src.cleaner.report import cleaning_report
from src.cleaner.status import fix_status
from src.cleaner.whitespace import trim_values
from src.config import ADDRESS_MAX_LEN, ADDRESS_MIN_LEN

# What other files can import from this folder. pipeline.py uses all three.
__all__ = ["clean", "cleaning_report", "rejected_rows"]

# The cleaning steps, run in this order: (name, what it does, function).
STEPS = [
    ("Trim whitespace / placeholders", "strip spaces; treat N/A, null, none as missing", trim_values),
    ("customer_id", "drop rows without an id; restore duplicate ids from email", fix_ids),
    ("Email", "lowercase; remove values that are not something@domain.tld", fix_emails),
    ("Names", "Title Case; strip stray symbols; remove junk; recover from email", fix_names),
    ("Phone", "normalize to XXX-XXX-XXXX; remove impossible numbers", fix_phones),
    ("Dates", "convert to YYYY-MM-DD; remove impossible, future, >150-year-old", fix_dates),
    ("Income", "remove negative, >$10M and non-numeric values; 2 decimals", fix_income),
    ("Account status", "lowercase; remove values outside active/inactive/suspended", fix_status),
    ("Address", f"remove addresses outside {ADDRESS_MIN_LEN}-{ADDRESS_MAX_LEN} characters", fix_address),
]


# Run every step and add the dq_flags and needs_review columns.
# Returns the cleaned table and the log of what changed.
def clean(raw):
    df = raw.copy().astype(object)
    log = CleaningLog()

    for name, description, step in STEPS:
        changes_before = len(log.changes)
        df = step(df, log)
        log.steps.append((name, description, len(log.changes) - changes_before))

    df["dq_flags"] = [";".join(log.flags.get(i, [])) for i in df.index]
    df["needs_review"] = [i in log.flags for i in df.index]
    return df.reset_index(drop=True), log
