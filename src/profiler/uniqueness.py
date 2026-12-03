from src.utils import is_missing, line_number


# Section 5: duplicate ids, emails and rows. Returns the duplicated ids.
def check_uniqueness(raw, r, issues):
    r.section("Duplicates")

    # Count how often each id appears.
    id_counts = {}
    for cid in raw["customer_id"]:
        id_counts[cid.strip()] = id_counts.get(cid.strip(), 0) + 1
    dup_ids = sorted([cid for cid, count in id_counts.items() if count > 1], key=int)

    rows = []
    for cid in dup_ids:
        for i in raw.index:
            if raw.at[i, "customer_id"].strip() == cid:
                issues["duplicate customer_id"].add(i)
                name = f"{raw.at[i, 'first_name']} {raw.at[i, 'last_name']}"
                rows.append([cid, line_number(i), name, raw.at[i, "email"]])

    r.kv("customer_id unique?", "NO" if dup_ids else "yes")
    r.kv("Distinct ids repeated", len(dup_ids))
    r.kv("Rows involved", len(rows))
    r.table(["customer_id", "line", "name", "email"], rows)

    # Count emails that appear more than once (ignoring case).
    email_counts = {}
    for email in raw["email"]:
        if not is_missing(email):
            email = email.strip().lower()
            email_counts[email] = email_counts.get(email, 0) + 1
    dup_emails = [email for email, count in email_counts.items() if count > 1]

    r.kv("Duplicate email addresses", len(dup_emails))
    r.kv("Fully duplicated rows", raw.duplicated(keep=False).sum())
    return dup_ids
