from collections import defaultdict

from src.config import ISO_DATE_REGEX, PHONE_STANDARD_REGEX
from src.utils import is_missing, line_number, normalize_phone, parse_date, parse_iso_date, shape_of


# Section 4: phones grouped by format, and dates not in YYYY-MM-DD.
def check_formats(raw, r, issues):
    r.section("4. FORMAT ISSUES")
    r.line("  4a. Phone numbers not in XXX-XXX-XXXX format")
    shapes = defaultdict(list)
    for i, v in raw["phone"].items():
        if is_missing(v) or PHONE_STANDARD_REGEX.match(v):
            continue
        issues["non-standard phone"].add(i)
        shapes[shape_of(v)].append((i, v))
    rows = []
    for shape, items in sorted(shapes.items(), key=lambda kv: -len(kv[1])):
        fixable = "yes" if normalize_phone(items[0][1]) else "no"
        rows.append([shape, len(items), fixable, ", ".join(f"{v} (line {line_number(i)})" for i, v in items[:3])])
    r.table(["pattern", "count", "fixable", "examples"], rows, max_col_width=60)

    for col in ("date_of_birth", "created_date"):
        r.line()
        r.line(f"  4{'b' if col == 'date_of_birth' else 'c'}. {col} values not in valid YYYY-MM-DD")
        rows = []
        for i, v in raw[col].items():
            if is_missing(v) or (ISO_DATE_REGEX.match(v.strip()) and parse_iso_date(v)):
                continue
            parsed, fmt = parse_date(v)
            if parsed:
                kind = f"other format ({fmt})"
                issues[f"non-ISO {col}"].add(i)
            elif ISO_DATE_REGEX.match(v.strip()):
                kind = "impossible calendar date"
                issues[f"invalid {col}"].add(i)
            else:
                kind = "unparseable"
                issues[f"invalid {col}"].add(i)
            rows.append([line_number(i), raw.at[i, "customer_id"], v, kind])
        r.table(["line", "id", "value", "problem"], rows)
