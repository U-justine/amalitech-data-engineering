"""Part 3: checks every value against the rules from the brief.

We use a small custom validator (plain Python) instead of a library like Pandera:
nothing extra to install, every failure is reported with its line and column,
and the same rules run on the raw and the cleaned data.
"""

import pandas as pd

from src.config import (
    ADDRESS_MAX_LEN, ADDRESS_MIN_LEN, EMAIL_REGEX, EXPECTED_COLUMNS, INCOME_MAX,
    INTEGER_REGEX, ISO_DATE_REGEX, MAX_AGE_YEARS, NAME_MAX_LEN, NAME_MIN_LEN, NAME_REGEX,
    PHONE_STANDARD_REGEX, RUN_DATE, VALID_STATUSES,
)
from src.report_writer import Report, pct
from src.utils import age_in_years, is_missing, line_number, parse_iso_date, to_float

# Every rule, as (column, rule name, passes when). Used for the report.
RULES = [
    ("customer_id", "is_integer", "whole number"),
    ("customer_id", "positive", "greater than 0"),
    ("customer_id", "unique", "no other row has the same id"),
    ("first_name", "length_2_50", f"{NAME_MIN_LEN}-{NAME_MAX_LEN} characters"),
    ("first_name", "alphabetic", "letters only (space, ' and - allowed between letters)"),
    ("last_name", "length_2_50", f"{NAME_MIN_LEN}-{NAME_MAX_LEN} characters"),
    ("last_name", "alphabetic", "letters only (space, ' and - allowed between letters)"),
    ("email", "valid_format", "something@domain.tld"),
    ("phone", "format_XXX-XXX-XXXX", "normalized XXX-XXX-XXXX"),
    ("date_of_birth", "valid_date_YYYY-MM-DD", "real date in YYYY-MM-DD"),
    ("date_of_birth", "not_in_future", f"on or before {RUN_DATE}"),
    ("date_of_birth", "age_<=_150", f"age {MAX_AGE_YEARS} or less"),
    ("address", "length_10_200", f"{ADDRESS_MIN_LEN}-{ADDRESS_MAX_LEN} characters"),
    ("income", "numeric", "parses as a number"),
    ("income", "non_negative", ">= 0"),
    ("income", "max_10M", f"<= {INCOME_MAX:,}"),
    ("account_status", "allowed_value", "one of: active, inactive, suspended"),
    ("created_date", "valid_date_YYYY-MM-DD", "real date in YYYY-MM-DD"),
    ("created_date", "not_in_future", f"on or before {RUN_DATE}"),
    ("(every column)", "not_empty", "value present (blank or N/A fails)"),
]


# Return the names of the rules one value breaks (an empty list means it passes).
def check_value(column, value):
    failed = []

    if column == "customer_id":
        if not INTEGER_REGEX.match(value):
            failed.append("is_integer")
        elif int(value) <= 0:
            failed.append("positive")

    elif column in ("first_name", "last_name"):
        if len(value) < NAME_MIN_LEN or len(value) > NAME_MAX_LEN:
            failed.append("length_2_50")
        if not NAME_REGEX.match(value):
            failed.append("alphabetic")

    elif column == "email":
        if not EMAIL_REGEX.match(value):
            failed.append("valid_format")

    elif column == "phone":
        if not PHONE_STANDARD_REGEX.match(value):
            failed.append("format_XXX-XXX-XXXX")

    elif column in ("date_of_birth", "created_date"):
        failed += check_date(column, value)

    elif column == "address":
        if len(value) < ADDRESS_MIN_LEN or len(value) > ADDRESS_MAX_LEN:
            failed.append("length_10_200")

    elif column == "income":
        number = to_float(value)
        if number is None:
            failed.append("numeric")
        elif number < 0:
            failed.append("non_negative")
        elif number > INCOME_MAX:
            failed.append("max_10M")

    elif column == "account_status":
        if value not in VALID_STATUSES:
            failed.append("allowed_value")

    return failed


# Date rules: a real YYYY-MM-DD date, not in the future, and age 150 or less for birth dates.
def check_date(column, value):
    date = parse_iso_date(value) if ISO_DATE_REGEX.match(value) else None
    if date is None:
        return ["valid_date_YYYY-MM-DD"]
    if date > RUN_DATE:
        return ["not_in_future"]
    if column == "date_of_birth" and age_in_years(date, RUN_DATE) > MAX_AGE_YEARS:
        return ["age_<=_150"]
    return []


# Check every value in the table. With allow_missing=True (used after cleaning),
# blank values are counted but not failed, because the cleaner has flagged those rows.
# Returns a dict with the number of rows, a table of failures, and the allowed blanks.
def validate(df, allow_missing=False):
    failures = []
    missing_allowed = {}

    for i in df.index:
        for col in EXPECTED_COLUMNS:
            value = df.at[i, col]
            if is_missing(value):
                if allow_missing and col != "customer_id":
                    missing_allowed[col] = missing_allowed.get(col, 0) + 1
                else:
                    failures.append([line_number(i), df.at[i, "customer_id"], col, "not_empty", value or ""])
                continue
            for rule in check_value(col, str(value)):
                failures.append([line_number(i), df.at[i, "customer_id"], col, rule, str(value)])

    # customer_id must be unique across the whole table.
    id_counts = {}
    for cid in df["customer_id"]:
        id_counts[cid] = id_counts.get(cid, 0) + 1
    for i in df.index:
        cid = df.at[i, "customer_id"]
        if not is_missing(cid) and id_counts[cid] > 1:
            failures.append([line_number(i), cid, "customer_id", "unique", str(cid)])

    failures = pd.DataFrame(failures, columns=["line", "customer_id", "column", "rule", "value"])
    failures = failures.sort_values(["line", "column", "rule"]).reset_index(drop=True)
    return {"rows": len(df), "failures": failures, "missing_allowed": missing_allowed}


# Number of rows with at least one failure.
def rows_failed(result):
    return result["failures"]["line"].nunique()


# Number of failures for each (column, rule) pair.
def count_by_rule(result):
    counts = {}
    for _, failure in result["failures"].iterrows():
        key = (failure["column"], failure["rule"])
        counts[key] = counts.get(key, 0) + 1
    return counts


# Write the summary block for one validation run.
def add_summary(r, title, result):
    failed = rows_failed(result)
    passed = result["rows"] - failed
    r.section(title)
    r.kv("Rows checked", result["rows"])
    r.kv("Total rule failures", len(result["failures"]))
    r.kv("Rows with >= 1 failure", f"{failed} ({pct(failed, result['rows'])})")
    r.kv("Rows passing every rule", f"{passed} ({pct(passed, result['rows'])})")
    r.kv("Result", "PASS" if len(result["failures"]) == 0 else "FAIL")
    if result["missing_allowed"]:
        r.line()
        r.line("Blank values accepted because the row is flagged in dq_flags:")
        r.table(["column", "flagged missing"], sorted(result["missing_allowed"].items()))
    r.line()
    rows = [[col, rule, n] for (col, rule), n in sorted(count_by_rule(result).items())]
    r.table(["column", "rule", "failures"], rows)


# Build validation_results.txt from the raw and the cleaned validation runs.
def validation_report(before, after):
    r = Report("Validation results", "Part 3: rule checks before and after cleaning")

    r.section("Rules")
    r.table(["column", "rule", "passes when"], RULES, max_col_width=56)

    add_summary(r, "Raw data", before)
    r.section("Raw data: every failure")
    r.table(["line", "customer_id", "column", "rule", "value"], before["failures"].values.tolist(), max_col_width=48)

    add_summary(r, "Cleaned data (checked again)", after)
    r.section("Cleaned data: failures left")
    r.table(["line", "customer_id", "column", "rule", "value"], after["failures"].values.tolist(), max_col_width=48)

    r.section("Before and after cleaning")
    raw_counts = count_by_rule(before)
    clean_counts = count_by_rule(after)
    rows = []
    for key in sorted(set(raw_counts) | set(clean_counts)):
        rows.append([key[0], key[1], raw_counts.get(key, 0), clean_counts.get(key, 0)])
    r.table(["column", "rule", "raw", "cleaned"], rows)
    return r
