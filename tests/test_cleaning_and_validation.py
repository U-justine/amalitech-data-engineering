import pandas as pd

from src.cleaner import clean, rejected_rows
from src.config import EXPECTED_COLUMNS
from src.validator import validate

# One customer row with every value valid. Tests copy it and change one thing.
GOOD = {
    "customer_id": "1", "first_name": "Linda", "last_name": "Smith",
    "email": "linda.smith1@example.net", "phone": "450-428-3286", "date_of_birth": "1992-02-22",
    "address": "9035 Oak Avenue, Arlington, VA 22201", "income": "117447.43",
    "account_status": "active", "created_date": "2016-04-08",
}


# Build a small table: one GOOD row per override, with the given values changed.
def frame(*overrides):
    rows = [{**GOOD, **o} for o in overrides]
    return pd.DataFrame(rows, columns=EXPECTED_COLUMNS).astype(object)


# The set of rule names a table breaks.
def rules_failed(df):
    return set(validate(df)["failures"]["rule"])


# A row with nothing wrong passes every rule.
def test_good_row_passes():
    assert len(validate(frame({}))["failures"]) == 0


# The validator catches each kind of problem in the raw data.
def test_validator_catches_raw_problems():
    assert "unique" in rules_failed(frame({}, {}))
    assert "non_negative" in rules_failed(frame({"income": "-5"}))
    assert "max_10M" in rules_failed(frame({"income": "48585388.93"}))
    assert "allowed_value" in rules_failed(frame({"account_status": "ACTIVE-ish"}))
    assert "valid_date_YYYY-MM-DD" in rules_failed(frame({"date_of_birth": "2024-02-30"}))
    assert "not_empty" in rules_failed(frame({"address": "N/A"}))


# A duplicate id gets the number from its email, and the row is kept.
def test_duplicate_id_is_restored_from_email_not_dropped():
    cleaned, _ = clean(frame({}, {"email": "anna.lee7@example.com", "first_name": "Anna", "last_name": "Lee"}))
    assert len(cleaned) == 2
    assert cleaned["customer_id"].tolist() == ["1", "7"]
    assert "customer_id_restored_from_email" in cleaned.at[1, "dq_flags"]


# If the email's number is already taken, the next free id is used.
def test_duplicate_id_gets_next_free_id_when_email_has_no_free_number():
    cleaned, _ = clean(frame({}, {"email": "anna.lee1@example.com", "first_name": "Anna", "last_name": "Lee"}))
    assert cleaned["customer_id"].tolist() == ["1", "2"]
    assert "customer_id_reassigned_from_1" in cleaned.at[1, "dq_flags"]


# Names get Title Case, and a blank first name is filled from the email.
def test_name_fixes_and_recovery_from_email():
    cleaned, _ = clean(frame(
        {"first_name": "  JOSEPH ", "last_name": "martinez", "email": "joseph.martinez1@example.net"},
        {"customer_id": "2", "first_name": "", "last_name": "Clark", "email": "andrew.clark2@example.com"},
    ))
    assert cleaned.at[0, "first_name"] == "Joseph"
    assert cleaned.at[0, "last_name"] == "Martinez"
    assert cleaned.at[1, "first_name"] == "Andrew"
    assert "first_name_imputed_from_email" in cleaned.at[1, "dq_flags"]


# Values that can't be fixed are blanked and the row is flagged.
def test_unfixable_values_are_blanked_and_flagged():
    cleaned, _ = clean(frame({"income": "-15292.13", "account_status": "closed", "phone": "555-CALL-NOW"}))
    row = cleaned.iloc[0]
    assert row["income"] is None and row["account_status"] is None and row["phone"] is None
    for flag in ("income_negative", "status_invalid", "phone_invalid"):
        assert flag in row["dq_flags"]
    assert row["needs_review"]


# After cleaning, the data passes the validator, and formats are fixed.
def test_cleaned_data_passes_revalidation():
    raw = frame({"phone": "(796) 800-5240", "date_of_birth": "March 25, 1972", "account_status": " SUSPENDED "})
    cleaned, _ = clean(raw)
    assert len(validate(cleaned, allow_missing=True)["failures"]) == 0
    assert cleaned.at[0, "phone"] == "796-800-5240"
    assert cleaned.at[0, "date_of_birth"] == "1972-03-25"
    assert cleaned.at[0, "account_status"] == "suspended"


# Names like José and McDonald are not changed.
def test_accented_and_mixed_case_names_are_kept():
    cleaned, _ = clean(frame({"first_name": "José", "last_name": "McDonald"}))
    assert cleaned.at[0, "first_name"] == "José"
    assert cleaned.at[0, "last_name"] == "McDonald"


# A file where no row has a usable id is handled without crashing.
def test_all_bad_ids_does_not_crash():
    cleaned, log = clean(frame({"customer_id": "abc"}))
    assert len(cleaned) == 0
    assert len(log.dropped) == 1


# The rejected file holds only flagged rows, with the raw value and the reason.
def test_rejected_rows_keep_raw_values_and_reasons():
    raw = frame({}, {"customer_id": "2", "income": "-500"})
    cleaned, _ = clean(raw)
    rejected = rejected_rows(raw, cleaned)
    assert len(rejected) == 1
    assert rejected.iloc[0]["income"] == "-500"
    assert "income_negative" in rejected.iloc[0]["dq_flags"]
    assert rejected.iloc[0]["line"] == 3
