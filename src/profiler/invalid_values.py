from src.config import INCOME_MAX, MAX_AGE_YEARS, RUN_DATE
from src.utils import age_in_years, is_missing, line_number, parse_date, to_float


# List the impossible values in one row as (issue, column, problem) tuples.
def row_problems(raw, i):
    problems = []
    dob, _ = parse_date(raw.at[i, "date_of_birth"])
    created, _ = parse_date(raw.at[i, "created_date"])
    income = to_float(raw.at[i, "income"])

    if dob and dob > RUN_DATE:
        problems.append(("date_of_birth in future", "date_of_birth", "in the future"))
    elif dob and age_in_years(dob, RUN_DATE) > MAX_AGE_YEARS:
        age = age_in_years(dob, RUN_DATE)
        problems.append((f"age > {MAX_AGE_YEARS}", "date_of_birth", f"age {age} > {MAX_AGE_YEARS}"))

    if created and created > RUN_DATE:
        problems.append(("created_date in future", "created_date", "in the future"))
    if dob and created and created < dob:
        problems.append(("account created before birth", "created_date",
                         f"before date_of_birth {raw.at[i, 'date_of_birth']}"))

    if income is not None and income < 0:
        problems.append(("negative income", "income", "negative"))
    if income is not None and income > INCOME_MAX:
        problems.append(("income > $10M", "income", "above $10M cap"))
    if income is None and not is_missing(raw.at[i, "income"]):
        problems.append(("non-numeric income", "income", "not a number"))
    return problems


# Section 6: values that look fine but can't be true: future dates, age over 150, bad incomes.
def check_invalid_values(raw, r, issues):
    r.section("Impossible values")
    rows = []
    for i in raw.index:
        for issue, col, problem in row_problems(raw, i):
            issues[issue].add(i)
            rows.append([line_number(i), raw.at[i, "customer_id"], col, raw.at[i, col], problem])
    rows.sort()
    r.table(["line", "id", "column", "value", "problem"], rows)
