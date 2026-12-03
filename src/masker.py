"""Hides the personal data before the file is shared."""

from src.config import EMAIL_SEARCH_REGEX, INCOME_BANDS, MASK_INCOME, PHONE_SEARCH_REGEX
from src.report_writer import Report
from src.utils import is_missing, to_float


# John -> J***
def mask_name(value):
    if is_missing(value):
        return None
    return value.strip()[0].upper() + "***"


# john.doe@gmail.com -> j***@gmail.com
def mask_email(value):
    if is_missing(value) or "@" not in value:
        return None
    local, domain = value.split("@", 1)
    return local[0] + "***@" + domain


# 555-123-4567 -> ***-***-4567
def mask_phone(value):
    if is_missing(value):
        return None
    digits = "".join(ch for ch in value if ch.isdigit())
    if len(digits) < 4:
        return None
    return "***-***-" + digits[-4:]


# Any address -> [MASKED ADDRESS]
def mask_address(value):
    if is_missing(value):
        return None
    return "[MASKED ADDRESS]"


# 1985-03-15 -> 1985-**-**  (keeps only the year)
def mask_dob(value):
    if is_missing(value):
        return None
    return value[:4] + "-**-**"


# 117447.43 -> 100k-150k
def mask_income(value):
    number = to_float(value)
    if number is None:
        return None
    for low, high, label in INCOME_BANDS:
        if low <= number < high:
            return label
    return None


# Which function masks which column.
MASKERS = {
    "first_name": mask_name,
    "last_name": mask_name,
    "email": mask_email,
    "phone": mask_phone,
    "address": mask_address,
    "date_of_birth": mask_dob,
}
if MASK_INCOME:
    MASKERS["income"] = mask_income


# Return a copy of the table with every PII column masked.
def mask_dataframe(df):
    masked = df.copy()
    for col, mask in MASKERS.items():
        masked[col] = [mask(value) for value in df[col]]
    return masked


# Scan the masked table for anything that still looks like real PII.
# Returns how many emails, phones, addresses and names were found (all should be 0).
def leak_check(masked, original):
    real_addresses = {a for a in original["address"] if not is_missing(a)}
    real_names = {n for n in original["first_name"] if not is_missing(n)}
    real_names |= {n for n in original["last_name"] if not is_missing(n)}

    leaks = {"emails": 0, "phones": 0, "addresses": 0, "full_names": 0}
    for col in masked.columns:
        for value in masked[col]:
            if is_missing(value):
                continue
            text = str(value)
            if EMAIL_SEARCH_REGEX.search(text):
                leaks["emails"] += 1
            if PHONE_SEARCH_REGEX.search(text):
                leaks["phones"] += 1
            if text in real_addresses:
                leaks["addresses"] += 1
            if col in ("first_name", "last_name") and text in real_names:
                leaks["full_names"] += 1
    return leaks


# Show "(missing)" instead of a blank in the before/after tables.
def show(value):
    return "(missing)" if is_missing(value) else value


# Build masked_sample.txt: the rules, before/after examples and the leak check result.
def masked_sample_report(cleaned, masked, leaks, sample_size=8):
    r = Report("Masked sample", "Part 5: personal data before and after masking")

    r.section("Masking rules")
    rules = [
        ["first_name, last_name", "first letter + ***", "John -> J***"],
        ["email", "first letter of local part + ***@domain", "john.doe@gmail.com -> j***@gmail.com"],
        ["phone", "last 4 digits only", "555-123-4567 -> ***-***-4567"],
        ["address", "fully replaced", "-> [MASKED ADDRESS]"],
        ["date_of_birth", "year only", "1985-03-15 -> 1985-**-**"],
    ]
    if MASK_INCOME:
        rules.append(["income (extra)", "replaced by a band", "117447.43 -> 100k-150k"])
    rules.append(["customer_id, status, created_date", "kept", "needed for analysis/joins"])
    r.table(["column", "method", "example"], rules, max_col_width=46)

    # Show half clean rows and half flagged rows.
    clean_rows = [i for i in cleaned.index if not cleaned.at[i, "needs_review"]][: sample_size // 2]
    flagged_rows = [i for i in cleaned.index if cleaned.at[i, "needs_review"]][: sample_size - len(clean_rows)]

    r.section(f"Before and after ({len(clean_rows)} clean rows, {len(flagged_rows)} flagged rows)")
    columns = ["first_name", "last_name", "email", "phone", "date_of_birth", "address", "income"]
    for i in clean_rows + flagged_rows:
        title = f"customer_id {cleaned.at[i, 'customer_id']}"
        if cleaned.at[i, "dq_flags"]:
            title += f"   [flags: {cleaned.at[i, 'dq_flags']}]"
        r.sub(title)
        rows = [[col, show(cleaned.at[i, col]), show(masked.at[i, col])] for col in columns]
        r.table(["field", "before", "after"], rows, max_col_width=48)

    r.section("Leak check on customers_masked.csv")
    r.kv("Full email addresses found", leaks["emails"])
    r.kv("Phone numbers found", leaks["phones"])
    r.kv("Original addresses found", leaks["addresses"])
    r.kv("Original names found", leaks["full_names"])
    if any(leaks.values()):
        r.kv("Result", "FAIL, personal data still present")
    else:
        r.kv("Result", "PASS, no real personal data found")
    return r
