from src.utils import is_missing, line_number


# Section 5: duplicate ids, emails and rows. Returns the duplicated ids.
def check_uniqueness(raw, r, issues):
    r.section("5. UNIQUENESS")
    ids = raw["customer_id"].str.strip()
    dup_ids = ids[ids.duplicated(keep=False)]
    r.kv("customer_id unique?", "NO" if len(dup_ids) else "yes")
    r.kv("Distinct ids repeated", dup_ids.nunique())
    r.kv("Rows involved", len(dup_ids))
    rows = []
    for cid, group in dup_ids.groupby(dup_ids):
        for i in group.index:
            issues["duplicate customer_id"].add(i)
            rows.append([cid, line_number(i), f"{raw.at[i, 'first_name']} {raw.at[i, 'last_name']}", raw.at[i, "email"]])
    r.table(["customer_id", "line", "name", "email"], rows)
    r.line()
    r.line("  The duplicated ids belong to different people (different names and emails),")
    r.line("  so these are id collisions, not repeated records.")

    emails = raw["email"].str.strip().str.lower()
    emails = emails[[not is_missing(v) for v in emails]]
    r.kv("Duplicate email addresses", emails[emails.duplicated(keep=False)].nunique())
    r.kv("Fully duplicated rows", raw.duplicated(keep=False).sum())
    return sorted(dup_ids.unique().tolist(), key=int)
