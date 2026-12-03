from src.config import VALID_STATUSES


# Step 8: lowercase account_status; remove values not allowed.
def fix_status(df, log):
    for i in df.index:
        status = df.at[i, "account_status"]
        if status is None:
            log.flag(i, "status_missing")
            continue
        lower = status.lower()
        if lower not in VALID_STATUSES:
            log.change(df, i, "account_status", "invalid status removed", status, "")
            log.flag(i, "status_invalid")
            df.at[i, "account_status"] = None
        elif lower != status:
            log.change(df, i, "account_status", "lowercased", status, lower)
            df.at[i, "account_status"] = lower
    return df
