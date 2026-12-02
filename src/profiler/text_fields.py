from src.config import ADDRESS_MIN_LEN, EMAIL_REGEX, NAME_MAX_LEN, NAME_MIN_LEN, NAME_REGEX
from src.utils import is_missing, line_number


# False if a valid name isn't in Title Case; None if the name is invalid anyway
# (so it isn't reported twice).
def _title_ok(name):
    if not NAME_REGEX.match(name) or not (NAME_MIN_LEN <= len(name) <= NAME_MAX_LEN):
        return None
    return name == name.title()


# Section 8: bad names, invalid emails, short addresses and repeated junk values.
def check_text_fields(raw, r, issues):
    r.section("8. TEXT FIELD ISSUES")
    rows = []
    for col in ("first_name", "last_name"):
        for i, v in raw[col].items():
            if is_missing(v):
                continue
            core = v.strip()
            problems = []
            if v != core:
                problems.append("leading/trailing spaces")
            if not NAME_REGEX.match(core):
                problems.append("non-alphabetic characters")
            if not (NAME_MIN_LEN <= len(core) <= NAME_MAX_LEN):
                problems.append(f"length {len(core)}")
            if _title_ok(core) is False:
                problems.append("not Title Case")
            if problems:
                issues[f"bad {col}"].add(i)
                rows.append([line_number(i), raw.at[i, "customer_id"], col, v, "; ".join(problems)])
    r.line("  8a. Names")
    r.table(["line", "id", "column", "value", "problems"], rows)

    r.line()
    r.line("  8b. Emails failing the something@domain.tld pattern")
    rows = []
    for i, v in raw["email"].items():
        if not is_missing(v) and not EMAIL_REGEX.match(v.strip()):
            issues["invalid email"].add(i)
            rows.append([line_number(i), raw.at[i, "customer_id"], v])
    r.table(["line", "id", "value"], rows)

    r.line()
    r.line(f"  8c. Addresses shorter than {ADDRESS_MIN_LEN} characters")
    rows = []
    for i, v in raw["address"].items():
        if not is_missing(v) and len(v.strip()) < ADDRESS_MIN_LEN:
            issues["address too short"].add(i)
            rows.append([line_number(i), raw.at[i, "customer_id"], v])
    r.table(["line", "id", "value"], rows)

    # A value repeated across rows where every row should differ points to test or default data.
    r.line()
    r.line("  8d. Suspicious repeated values (same value in 2+ rows where values should differ)")
    rows = []
    for col in ("first_name", "email", "phone", "address"):
        values = raw[col].str.strip()
        values = values[[not is_missing(v) for v in values]]
        for value, count in values.value_counts().items():
            if count > 1 and (col != "first_name" or len(value) > NAME_MAX_LEN):
                rows.append([col, value, count])
    r.table(["column", "value", "rows"], rows, max_col_width=62)
    r.line("  Repeated junk values such as '1 A St' and '555-CALL-NOW' usually come from")
    r.line("  test data or default values in a source form.")
