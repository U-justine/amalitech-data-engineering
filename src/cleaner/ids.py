import re

from src.config import INTEGER_REGEX
from src.utils import line_number


# The number before the @ in an email, e.g. anthony.davis165@... -> 165 (None if there isn't one).
def id_from_email(email):
    if not email:
        return None
    match = re.search(r"(\d+)@", email)
    return int(match.group(1)) if match else None


# Step 2: drop rows with no usable id; fix duplicate ids.
def fix_ids(df, log):
    bad_rows = []
    for i in df.index:
        cid = df.at[i, "customer_id"]
        if cid is None or not INTEGER_REGEX.match(cid) or int(cid) <= 0:
            bad_rows.append(i)
    for i in bad_rows:
        log.dropped.append((line_number(i), df.at[i, "customer_id"], "no usable customer_id"))
        log.change(df, i, "customer_id", "row dropped (no usable id)", df.at[i, "customer_id"], "")
    df = df.drop(index=bad_rows)

    # The first row keeps its id. A later row with the same id gets the number from its
    # email (anthony.davis165@... -> 165) if no one else has it; otherwise the next free number.
    used = {int(cid) for cid in df["customer_id"]}
    next_id = max(used, default=0) + 1
    seen = set()
    for i in df.index:
        cid = int(df.at[i, "customer_id"])
        if cid not in seen:
            seen.add(cid)
            df.at[i, "customer_id"] = str(cid)
            continue

        email_id = id_from_email(df.at[i, "email"])
        if email_id and email_id not in used:
            new_id, action, flag = email_id, "duplicate id restored from email", "customer_id_restored_from_email"
        else:
            new_id, action, flag = next_id, "duplicate id reassigned", f"customer_id_reassigned_from_{cid}"
            next_id += 1
        log.change(df, i, "customer_id", action, str(cid), str(new_id))
        log.flag(i, flag)
        df.at[i, "customer_id"] = str(new_id)
        used.add(new_id)
        seen.add(new_id)
    return df
