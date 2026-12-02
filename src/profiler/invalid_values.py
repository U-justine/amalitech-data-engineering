from src.config import INCOME_MAX, MAX_AGE_YEARS, RUN_DATE
from src.utils import age_in_years, is_missing, line_number, parse_date, to_float


# Section 6: well-formed but impossible values - future dates, age > 150, bad incomes.
def check_invalid_values(raw, r, issues):
    r.section("6. INVALID VALUES")
    rows = []

    # Record one problem: the issue name for the summary, and a row for the table.
    def add(i, issue, col, problem):
        issues[issue].add(i)
        rows.append([line_number(i), raw.at[i, "customer_id"], col, raw.at[i, col], problem])

    for i in raw.index:
        dob, _ = parse_date(raw.at[i, "date_of_birth"])
        created, _ = parse_date(raw.at[i, "created_date"])
        income = to_float(raw.at[i, "income"])
        if dob and dob > RUN_DATE:
            add(i, "date_of_birth in future", "date_of_birth", "in the future")
        elif dob and age_in_years(dob, RUN_DATE) > MAX_AGE_YEARS:
            add(i, f"age > {MAX_AGE_YEARS}", "date_of_birth", f"age {age_in_years(dob, RUN_DATE)} > {MAX_AGE_YEARS}")
        if created and created > RUN_DATE:
            add(i, "created_date in future", "created_date", "in the future")
        if dob and created and created < dob:
            add(i, "account created before birth", "created_date", f"before date_of_birth {raw.at[i, 'date_of_birth']}")
        if income is not None and income < 0:
            add(i, "negative income", "income", "negative")
        if income is not None and income > INCOME_MAX:
            add(i, "income > $10M", "income", "above $10M cap")
        if not is_missing(raw.at[i, "income"]) and income is None:
            add(i, "non-numeric income", "income", "not a number")
    rows.sort()
    r.table(["line", "id", "column", "value", "problem"], rows)
    r.line()
    r.line("  Unparseable dates such as 'not-a-date' and '13/40/2026' are listed in section 4.")
