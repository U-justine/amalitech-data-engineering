from src.config import ADDRESS_MIN_LEN, EMAIL_REGEX, NAME_MAX_LEN, NAME_MIN_LEN, NAME_REGEX
from src.utils import is_missing, line_number


# List what is wrong with one name (an empty list means it's fine).
def name_problems(name):
    problems = []
    clean = name.strip()
    if name != clean:
        problems.append("leading/trailing spaces")
    if not NAME_REGEX.match(clean):
        problems.append("non-alphabetic characters")
    if len(clean) < NAME_MIN_LEN or len(clean) > NAME_MAX_LEN:
        problems.append(f"length {len(clean)}")
    # Only check the case of names that are otherwise valid, so nothing is reported twice.
    if not problems and clean != clean.title():
        problems.append("not Title Case")
    return problems


# Section 8: bad names, invalid emails, short addresses and repeated junk values.
def check_text_fields(raw, r, issues):
    r.section("Names, emails and addresses")

    rows = []
    for col in ("first_name", "last_name"):
        for i in raw.index:
            name = raw.at[i, col]
            if is_missing(name):
                continue
            problems = name_problems(name)
            if problems:
                issues[f"bad {col}"].add(i)
                rows.append([line_number(i), raw.at[i, "customer_id"], col, name, "; ".join(problems)])
    r.sub("Names")
    r.table(["line", "id", "column", "value", "problems"], rows)

    rows = []
    for i in raw.index:
        email = raw.at[i, "email"]
        if not is_missing(email) and not EMAIL_REGEX.match(email.strip()):
            issues["invalid email"].add(i)
            rows.append([line_number(i), raw.at[i, "customer_id"], email])
    r.sub("Emails not in the something@domain.tld format")
    r.table(["line", "id", "value"], rows)

    rows = []
    for i in raw.index:
        address = raw.at[i, "address"]
        if not is_missing(address) and len(address.strip()) < ADDRESS_MIN_LEN:
            issues["address too short"].add(i)
            rows.append([line_number(i), raw.at[i, "customer_id"], address])
    r.sub(f"Addresses shorter than {ADDRESS_MIN_LEN} characters")
    r.table(["line", "id", "value"], rows)

    # The same value in several rows, where every row should be different,
    # usually means test data or a default value from a form.
    rows = []
    for col in ("first_name", "email", "phone", "address"):
        counts = {}
        for value in raw[col]:
            if not is_missing(value):
                value = value.strip()
                counts[value] = counts.get(value, 0) + 1
        for value, count in counts.items():
            if count < 2:
                continue
            # Repeated first names are normal; only flag the absurdly long ones.
            if col == "first_name" and len(value) <= NAME_MAX_LEN:
                continue
            rows.append([col, value, count])
    r.sub("Same value in several rows (likely junk)")
    r.table(["column", "value", "rows"], rows, max_col_width=62)
