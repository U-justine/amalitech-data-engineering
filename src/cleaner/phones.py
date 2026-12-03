from src.utils import normalize_phone


# Step 5: format phones as XXX-XXX-XXXX; remove fake ones.
def fix_phones(df, log):
    for i in df.index:
        phone = df.at[i, "phone"]
        if phone is None:
            log.flag(i, "phone_missing")
            continue
        fixed = normalize_phone(phone)
        if fixed is None:
            log.change(df, i, "phone", "invalid phone removed", phone, "")
            log.flag(i, "phone_invalid")
            df.at[i, "phone"] = None
        elif fixed != phone:
            log.change(df, i, "phone", "normalized to XXX-XXX-XXXX", phone, fixed)
            df.at[i, "phone"] = fixed
    return df
