import pandas as pd

from src.config import EXPECTED_COLUMNS
from src.profiler import profile
from tests.test_cleaning_and_validation import GOOD


# Build a raw-style table (all text) from a list of overrides to the GOOD row.
def raw_frame(*overrides):
    return pd.DataFrame([{**GOOD, **o} for o in overrides], columns=EXPECTED_COLUMNS).astype(object)


# Clean data gives no issues.
def test_clean_data_has_no_issues():
    raw = raw_frame({}, {"customer_id": "2", "email": "anna.lee2@example.com", "first_name": "Anna", "last_name": "Lee"})
    _, summary = profile(raw, raw)
    assert summary["rows_with_issues"] == 0


# The profiler finds duplicate ids, bad phones, bad incomes, bad statuses and impossible ages.
def test_profiler_finds_the_main_problems():
    raw = raw_frame(
        {},
        {"phone": "555-CALL-NOW"},                    # duplicate id 1 + bad phone
        {"customer_id": "3", "income": "-500"},       # negative income
        {"customer_id": "4", "account_status": "closed", "date_of_birth": "1838-02-28"},
    )
    _, summary = profile(raw, raw)
    issues = summary["issue_counts"]
    assert summary["duplicate_ids"] == ["1"]
    assert issues["non-standard phone"] == 1
    assert issues["negative income"] == 1
    assert issues["non-standard account_status"] == 1
    assert issues["age > 150"] == 1
