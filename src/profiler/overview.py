from src.config import EXPECTED_COLUMNS, RUN_DATE


# Section 1: basics - size and schema.
def check_overview(raw, r):
    r.section("1. OVERVIEW")
    r.kv("Rows", len(raw))
    r.kv("Columns", len(raw.columns))
    r.kv("Schema matches expected", "yes" if list(raw.columns) == EXPECTED_COLUMNS else "no")
    r.kv("Reference date (age/future checks)", RUN_DATE.isoformat())
