from src.config import EMAIL_REGEX


# Step 3: lowercase emails, remove invalid ones (before names, which use them).
def fix_emails(df, log):
    for i in df.index:
        email = df.at[i, "email"]
        if email is None:
            log.flag(i, "email_missing")
            continue
        lower = email.lower()
        if not EMAIL_REGEX.match(lower):
            log.change(df, i, "email", "invalid email removed", email, "")
            log.flag(i, "email_invalid")
            df.at[i, "email"] = None
        elif lower != email:
            log.change(df, i, "email", "lowercased", email, lower)
            df.at[i, "email"] = lower
    return df
