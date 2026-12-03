from src.config import ISO_DATE_REGEX, PHONE_STANDARD_REGEX
from src.utils import is_missing, line_number, normalize_phone, parse_date, parse_iso_date, shape_of


# Section 4: phones grouped by format, and dates not in YYYY-MM-DD.
def check_formats(raw, r, issues):
    r.section("Formats")
    check_phone_formats(raw, r, issues)
    check_date_formats(raw, r, issues, "date_of_birth")
    check_date_formats(raw, r, issues, "created_date")


# Group non-standard phones by their pattern, e.g. "(999) 999-9999".
def check_phone_formats(raw, r, issues):
    groups = {}  # pattern -> list of (row, phone)
    for i in raw.index:
        phone = raw.at[i, "phone"]
        if is_missing(phone) or PHONE_STANDARD_REGEX.match(phone):
            continue
        issues["non-standard phone"].add(i)
        groups.setdefault(shape_of(phone), []).append((i, phone))

    rows = []
    for pattern, items in groups.items():
        fixable = "yes" if normalize_phone(items[0][1]) else "no"
        examples = []
        for i, phone in items[:3]:
            examples.append(f"{phone} (line {line_number(i)})")
        rows.append([pattern, len(items), fixable, ", ".join(examples)])
    rows.sort(key=lambda row: row[1], reverse=True)  # most common pattern first

    r.sub("Phones not in XXX-XXX-XXXX")
    r.table(["pattern", "count", "fixable", "examples"], rows, max_col_width=60)


# List dates that are not a real date in YYYY-MM-DD, and say why.
def check_date_formats(raw, r, issues, col):
    rows = []
    for i in raw.index:
        value = raw.at[i, col]
        if is_missing(value):
            continue
        if ISO_DATE_REGEX.match(value.strip()) and parse_iso_date(value):
            continue  # already correct

        parsed, fmt = parse_date(value)
        if parsed:
            problem = f"other format ({fmt})"
            issues[f"non-ISO {col}"].add(i)
        elif ISO_DATE_REGEX.match(value.strip()):
            problem = "impossible calendar date"
            issues[f"invalid {col}"].add(i)
        else:
            problem = "unparseable"
            issues[f"invalid {col}"].add(i)
        rows.append([line_number(i), raw.at[i, "customer_id"], value, problem])
    r.sub(f"{col} not a real YYYY-MM-DD date")
    r.table(["line", "id", "value", "problem"], rows)
