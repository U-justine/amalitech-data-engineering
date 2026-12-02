"""Part 1 - Exploratory data quality analysis of the raw file.

Each report section lives in its own file in this folder.
"""
from collections import defaultdict

from src.profiler.completeness import check_completeness
from src.profiler.data_types import check_data_types
from src.profiler.formats import check_formats
from src.profiler.invalid_values import check_invalid_values
from src.profiler.overview import check_overview
from src.profiler.status import check_status
from src.profiler.summary import summarize
from src.profiler.text_fields import check_text_fields
from src.profiler.uniqueness import check_uniqueness
from src.report_writer import Report


# Run all nine checks in order and write the report. Returns the report and a
# summary dict that the pipeline uses for its execution report.
def profile(raw, inferred):
    r = Report("Data Quality Report", "Part 1 - Exploratory profile of customers_raw.csv")
    issues = defaultdict(set)  # issue name -> rows that have it

    check_overview(raw, r)
    check_completeness(raw, r, issues)
    check_data_types(raw, inferred, r)
    check_formats(raw, r, issues)
    dup_ids = check_uniqueness(raw, r, issues)
    check_invalid_values(raw, r, issues)
    check_status(raw, r, issues)
    check_text_fields(raw, r, issues)
    affected = summarize(raw, r, issues)

    summary = {
        "rows": len(raw),
        "rows_with_issues": len(affected),
        "issue_counts": {name: len(idx) for name, idx in issues.items() if idx},
        "duplicate_ids": dup_ids,
    }
    return r, summary
