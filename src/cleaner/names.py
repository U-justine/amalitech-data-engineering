import re

from src.config import EMAIL_NAME_PATTERN, NAME_MAX_LEN, NAME_MIN_LEN, NAME_REGEX
from src.utils import is_missing


# True if a name is 2-50 letters (space, ' and - allowed between letters).
def is_valid_name(name):
    return (not is_missing(name)
            and NAME_MIN_LEN <= len(name) <= NAME_MAX_LEN
            and NAME_REGEX.match(name) is not None)


# Title Case only names that are ALL CAPS or all lowercase, so McDonald stays McDonald.
def fix_case(name):
    if name.isupper() or name.islower():
        return name.title()
    return name


# Split an email like john.doe123@... into ("john", "doe"), or (None, None) if it doesn't fit.
def split_email(email):
    if not email:
        return None, None
    match = EMAIL_NAME_PATTERN.match(email.split("@")[0])
    if not match:
        return None, None
    return match.group(1), match.group(2)


# Step 4: tidy names, remove junk, fill gaps from the email.
def fix_names(df, log):
    for col in ("first_name", "last_name"):
        for i in df.index:
            name = df.at[i, col]
            if name is None:
                continue
            # Drop digits and symbols at the ends (Smith$ -> Smith), but keep letters like é.
            candidate = re.sub(r"^[\W\d_]+|[\W\d_]+$", "", name)
            if is_valid_name(candidate):
                fixed = fix_case(candidate)
                if fixed != name:
                    action = "Title Case" if candidate == name else "stripped symbols + Title Case"
                    log.change(df, i, col, action, name, fixed)
                    df.at[i, col] = fixed
            else:
                log.change(df, i, col, "invalid name removed", name, "")
                log.flag(i, f"{col}_invalid")
                df.at[i, col] = None

    for i in df.index:
        fill_name(df, log, i)
    return df


# Fill a missing name from a first.last@ email, but only if the other name matches the row.
# Also flag rows that still have no name, or whose name and email disagree.
def fill_name(df, log, i):
    email_first, email_last = split_email(df.at[i, "email"])
    first = df.at[i, "first_name"]
    last = df.at[i, "last_name"]

    if email_first:
        if first is None and last and last.lower() == email_last and is_valid_name(email_first):
            first = email_first.title()
            df.at[i, "first_name"] = first
            log.change(df, i, "first_name", "imputed from email", "", first)
            log.flag(i, "first_name_imputed_from_email")
        elif last is None and first and first.lower() == email_first and is_valid_name(email_last):
            last = email_last.title()
            df.at[i, "last_name"] = last
            log.change(df, i, "last_name", "imputed from email", "", last)
            log.flag(i, "last_name_imputed_from_email")

    if first is None:
        log.flag(i, "first_name_missing")
    if last is None:
        log.flag(i, "last_name_missing")
    if email_first and first and last:
        if first.lower() != email_first or last.lower() != email_last:
            log.flag(i, "name_email_mismatch")
