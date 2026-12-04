"""Finds the personal data and scores the risk."""

from collections import Counter

from src.config import EMAIL_SEARCH_REGEX, EXPECTED_COLUMNS, PHONE_SEARCH_REGEX, ZIP_SEARCH_REGEX
from src.report_writer import Report, pct
from src.utils import is_missing

# For each column: (what kind of PII it is, how sensitive, why it matters).
PII_CATALOG = {
    "first_name": ("Direct identifier (name)", "Medium", "Identifies a person together with last name"),
    "last_name": ("Direct identifier (name)", "Medium", "Identifies a person together with first name"),
    "email": ("Direct identifier (contact)", "High", "Unique to a person; phishing, account takeover"),
    "phone": ("Direct identifier (contact)", "High", "SMS phishing, SIM-swap, voice scams"),
    "date_of_birth": ("Sensitive personal data", "High", "Common identity-verification answer"),
    "address": ("Direct identifier (location)", "High", "Physical location; identity theft, mail fraud"),
    "income": ("Sensitive financial data", "High", "Financial profile; targeted fraud, discrimination"),
    "customer_id": ("Internal identifier", "Low", "Only identifying if linked to other data"),
    "account_status": ("Account attribute", "Low", "Not PII alone; 'suspended' could be sensitive"),
    "created_date": ("Account attribute", "Low", "Not PII alone"),
}

# Points per field when scoring a record's risk.
WEIGHTS = {"High": 3, "Medium": 2, "Low": 0}


# Return (state, zip code) from an address like "..., Arlington, VA 22201", or (None, None).
def state_and_zip(address):
    if is_missing(address):
        return None, None
    match = ZIP_SEARCH_REGEX.search(address)
    if not match:
        return None, None
    return match.group(1), match.group(2)


# True if the row has a value in this column.
def has(df, i, col):
    return not is_missing(df.at[i, col])


# Section 1: label each column's PII type and sensitivity.
def classify_columns(cleaned, r):
    r.section("PII in each column")
    rows = []
    for col in EXPECTED_COLUMNS:
        category, level, why = PII_CATALOG[col]
        present = sum(1 for i in cleaned.index if has(cleaned, i, col))
        rows.append([col, category, level, f"{present} ({pct(present, len(cleaned))})", why])
    r.table(["column", "category", "sensitivity", "records with value", "risk"], rows, max_col_width=48)

    pii_columns = [col for col in EXPECTED_COLUMNS if PII_CATALOG[col][1] != "Low"]
    r.line()
    r.line(f"PII columns: {len(pii_columns)} of {len(EXPECTED_COLUMNS)} ({', '.join(pii_columns)}).")
    return pii_columns


# Section 2: scan every raw column with the email and phone regex,
# to find PII in any format and in any column.
def regex_scan(raw, cleaned, r):
    r.section("Regex scan of the raw file")
    r.line(f"Email pattern: {EMAIL_SEARCH_REGEX.pattern}")
    r.line(f"Phone pattern: {PHONE_SEARCH_REGEX.pattern}")
    r.line()

    rows = []
    found_elsewhere = []
    for col in EXPECTED_COLUMNS:
        values = [str(v) for v in raw[col] if not is_missing(v)]
        emails = sum(1 for v in values if EMAIL_SEARCH_REGEX.search(v))
        phones = sum(1 for v in values if PHONE_SEARCH_REGEX.search(v))
        if col in ("email", "phone") or emails or phones:
            rows.append([col, len(values), emails, phones])
        if col not in ("email", "phone") and (emails or phones):
            found_elsewhere.append(col)
    r.table(["column", "non-empty values", "email matches", "phone matches"], rows)

    missed_emails = [v for v in raw["email"] if not is_missing(v) and not EMAIL_SEARCH_REGEX.search(v)]
    missed_phones = [v for v in raw["phone"] if not is_missing(v) and not PHONE_SEARCH_REGEX.search(v)]
    r.line()
    r.line(f"email values the regex did not recognise ({len(missed_emails)}): {', '.join(missed_emails) or 'none'}")
    r.line(f"phone values the regex did not recognise ({len(missed_phones)}): {', '.join(missed_phones) or 'none'}")
    r.line(f"PII found outside its own column: {', '.join(found_elsewhere) or 'none'}")

    domains = Counter()
    for email in cleaned["email"]:
        if not is_missing(email):
            domains[email.split("@")[1]] += 1
    r.sub("Email domains")
    r.table(["domain", "count"], domains.most_common())


# Section 3: combinations of fields that identify a person, even without a name.
def reid_risk(cleaned, r):
    n = len(cleaned)
    with_name = 0
    identity_kit = 0
    name_and_income = 0
    dob_zip_pairs = []

    for i in cleaned.index:
        has_name = has(cleaned, i, "first_name") and has(cleaned, i, "last_name")
        has_contact = has(cleaned, i, "email") or has(cleaned, i, "phone")
        _, zip_code = state_and_zip(cleaned.at[i, "address"])

        if has_name:
            with_name += 1
        if has_name and has(cleaned, i, "date_of_birth") and has(cleaned, i, "address") and has_contact:
            identity_kit += 1
        if has_name and has(cleaned, i, "income"):
            name_and_income += 1
        if has(cleaned, i, "date_of_birth") and zip_code:
            dob_zip_pairs.append((cleaned.at[i, "date_of_birth"], zip_code))

    # A DOB + ZIP pair that appears only once points to exactly one person.
    pair_counts = Counter(dob_zip_pairs)
    unique_pairs = sum(1 for pair in dob_zip_pairs if pair_counts[pair] == 1)

    r.section("Re-identification risk")
    r.kv("Records with full name", f"{with_name} ({pct(with_name, n)})")
    r.kv("Records with name + DOB + address + contact", f"{identity_kit} ({pct(identity_kit, n)})")
    r.kv("Records with DOB + ZIP code", f"{len(dob_zip_pairs)} ({pct(len(dob_zip_pairs), n)})")
    r.kv("...of which DOB + ZIP is unique", f"{unique_pairs} ({pct(unique_pairs, len(dob_zip_pairs))})")
    r.kv("Records with name + income", name_and_income)
    return identity_kit


# Section 4: score each record by the sensitive fields it holds.
def risk_scores(cleaned, r):
    max_score = sum(WEIGHTS[PII_CATALOG[col][1]] for col in EXPECTED_COLUMNS)
    scores = []
    for i in cleaned.index:
        score = 0
        for col in EXPECTED_COLUMNS:
            if has(cleaned, i, col):
                score += WEIGHTS[PII_CATALOG[col][1]]
        scores.append(score)

    bands = {"High": 0, "Medium": 0, "Low": 0}
    for score in scores:
        if score >= 15:
            bands["High"] += 1
        elif score >= 8:
            bands["Medium"] += 1
        else:
            bands["Low"] += 1

    n = len(cleaned)
    r.section("Risk score per record")
    r.line("Score = sum of weights of PII fields present (High = 3, Medium = 2, Low = 0).")
    r.line(f"Maximum possible score: {max_score}. Bands: >= 15 High, 8-14 Medium, < 8 Low.")
    r.table(["risk band", "records", "share"], [[band, count, pct(count, n)] for band, count in bands.items()])
    r.kv("Average score", f"{sum(scores) / n:.1f} / {max_score}")
    r.line()
    r.table(["score", "records"], sorted(Counter(scores).items(), reverse=True))
    return bands


# Section 5: how many people and states a leak would affect.
def breach_impact(cleaned, r):
    states = Counter()
    for address in cleaned["address"]:
        state, _ = state_and_zip(address)
        if state:
            states[state] += 1

    r.section("If this file leaked")
    r.kv("Overall dataset sensitivity", "HIGH")
    r.kv("Individuals exposed", len(cleaned))
    r.kv("US states represented", f"{len(states)} ({', '.join(sorted(states))})")
    r.kv("California residents", states.get("CA", 0))
    # Count what a thief could use straight away.
    n = len(cleaned)
    contact = sum(1 for i in cleaned.index if has(cleaned, i, "email") or has(cleaned, i, "phone"))
    dob = sum(1 for i in cleaned.index if has(cleaned, i, "date_of_birth"))
    income = sum(1 for i in cleaned.index if has(cleaned, i, "income"))

    r.sub("What a leak would expose")
    r.bullet(f"{contact} of {n} people can be contacted by email or phone, so phishing and scam calls are easy.")
    r.bullet(f"{dob} people have a date of birth on file, a common answer to identity checks.")
    r.bullet(f"{income} people have an income on file, so attackers can pick the richest targets.")
    r.bullet("Name, DOB and address together are enough to open accounts in someone else's name.")
    r.bullet("Residents of several states are affected, so breach notice laws (for example California's) apply.")

    r.sub("What to do")
    r.bullet("Share only customers_masked.csv outside the data team.")
    r.bullet("Keep the raw and cleaned files encrypted and limit who can open them.")
    r.bullet("Delete fields that no one uses, such as full DOB when only age is needed.")
    r.bullet("More detail is in reflection.md.")
    return len(states)


# Run every PII check. Regex scanning uses the raw data; counts use the cleaned data.
# Returns the report and a summary dict for the execution report.
def detect_pii(raw, cleaned):
    r = Report("PII detection report", "Part 2: personal data in the customer file")
    pii_columns = classify_columns(cleaned, r)
    regex_scan(raw, cleaned, r)
    identity_kit = reid_risk(cleaned, r)
    bands = risk_scores(cleaned, r)
    states = breach_impact(cleaned, r)

    summary = {
        "pii_columns": pii_columns,
        "identity_kit_records": identity_kit,
        "risk_bands": bands,
        "states": states,
    }
    return r, summary
