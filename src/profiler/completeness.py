from src.config import EXPECTED_COLUMNS
from src.report_writer import pct
from src.utils import is_missing, is_placeholder


# Section 2: missing values per column (blanks and placeholders like N/A).
def check_completeness(raw, r, issues):
    n = len(raw)
    r.section("2. COMPLETENESS (missing values per column)")
    r.line("  'Blank' = empty or whitespace only. 'Placeholder' = text meaning nothing, e.g. N/A.")
    rows = []
    for col in EXPECTED_COLUMNS:
        blank = sum(1 for v in raw[col] if str(v).strip() == "")
        placeholder = sum(1 for v in raw[col] if is_placeholder(v))
        total = blank + placeholder
        for i, v in raw[col].items():
            if is_missing(v):
                issues[f"missing {col}"].add(i)
        rows.append([col, blank, placeholder, total, pct(total, n)])
    r.table(["column", "blank", "placeholder", "total missing", "% missing"], rows)

    cols_with_missing = [row[0] for row in rows if row[3] > 0]
    rows_any_missing = set().union(*[issues[f"missing {c}"] for c in EXPECTED_COLUMNS])
    r.line()
    r.line(f"  Columns with missing values: {', '.join(cols_with_missing) or 'none'}")
    r.line(f"  Rows with at least one missing value: {len(rows_any_missing)} ({pct(len(rows_any_missing), n)})")
