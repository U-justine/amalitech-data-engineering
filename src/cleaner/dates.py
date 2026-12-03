from src.config import MAX_AGE_YEARS, RUN_DATE
from src.utils import age_in_years, parse_date


# Step 6: convert dates to YYYY-MM-DD; remove impossible, future and >150-year-old dates.
def fix_dates(df, log):
    for col, label in (("date_of_birth", "dob"), ("created_date", "created_date")):
        for i in df.index:
            value = df.at[i, col]
            if value is None:
                log.flag(i, f"{label}_missing")
                continue

            date, fmt = parse_date(value)
            if date is None:
                problem, flag = "invalid date removed", f"{label}_invalid"
            elif date > RUN_DATE:
                problem, flag = "future date removed", f"{label}_in_future"
            elif col == "date_of_birth" and age_in_years(date, RUN_DATE) > MAX_AGE_YEARS:
                problem, flag = f"age > {MAX_AGE_YEARS} removed", "dob_implausible_age"
            else:
                problem = None

            if problem:
                log.change(df, i, col, problem, value, "")
                log.flag(i, flag)
                df.at[i, col] = None
            elif date.isoformat() != value:
                log.change(df, i, col, f"reformatted from {fmt}", value, date.isoformat())
                df.at[i, col] = date.isoformat()

    # An account can't be opened before birth. Flag only: we can't tell which date is wrong.
    # (ISO dates compare correctly as text.)
    for i in df.index:
        dob = df.at[i, "date_of_birth"]
        created = df.at[i, "created_date"]
        if dob and created and created < dob:
            log.flag(i, "created_before_birth")
    return df
