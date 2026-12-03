from src.config import INCOME_MAX, INCOME_MIN
from src.utils import to_float


# Step 7: keep incomes between $0 and $10M; remove anything else.
def fix_income(df, log):
    for i in df.index:
        value = df.at[i, "income"]
        if value is None:
            log.flag(i, "income_missing")
            continue
        number = to_float(value)
        if number is None:
            problem, flag = "non-numeric income removed", "income_invalid"
        elif number < INCOME_MIN:
            problem, flag = "negative income removed", "income_negative"
        elif number > INCOME_MAX:
            problem, flag = "income above $10M removed", "income_out_of_range"
        else:
            df.at[i, "income"] = f"{number:.2f}"  # always 2 decimals; too small a change to log
            continue
        log.change(df, i, "income", problem, value, "")
        log.flag(i, flag)
        df.at[i, "income"] = None
    return df
