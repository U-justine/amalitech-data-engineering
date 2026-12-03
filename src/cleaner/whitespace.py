from src.config import EXPECTED_COLUMNS
from src.utils import is_missing


# Step 1: trim spaces; turn placeholders like N/A into missing values.
def trim_values(df, log):
    for col in EXPECTED_COLUMNS:
        for i in df.index:
            value = df.at[i, col]
            if value is None:
                continue
            tidy = " ".join(str(value).split())  # also squeezes double spaces
            if is_missing(tidy):
                if str(value).strip() != "":
                    log.change(df, i, col, "placeholder -> missing", value, "")
                df.at[i, col] = None
            elif tidy != value:
                log.change(df, i, col, "trimmed whitespace", repr(value), repr(tidy))
                df.at[i, col] = tidy
    return df
