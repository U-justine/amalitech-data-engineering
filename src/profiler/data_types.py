from src.config import EXPECTED_COLUMNS, EXPECTED_TYPES, INTEGER_REGEX, ISO_DATE_REGEX
from src.utils import is_missing, parse_iso_date, to_float


# Section 3: what pandas infers for each column vs. the expected type.
def check_data_types(raw, inferred, r):
    r.section("3. DATA TYPES (what pandas infers vs. what the schema expects)")
    rows = []
    for col in EXPECTED_COLUMNS:
        expected = EXPECTED_TYPES[col]
        values = [v for v in raw[col] if not is_missing(v)]
        if expected == "integer":
            ok = sum(1 for v in values if INTEGER_REGEX.match(v.strip()))
        elif expected == "numeric":
            ok = sum(1 for v in values if to_float(v) is not None)
        elif expected == "date":
            ok = sum(1 for v in values if ISO_DATE_REGEX.match(v.strip()) and parse_iso_date(v))
        else:
            ok = len(values)
        rows.append([col, str(inferred[col].dtype), expected, f"{ok}/{len(values)}"])
    r.table(["column", "pandas infers", "expected", "non-missing values of expected type"], rows)
    r.line()
    r.line("  Note: date_of_birth and created_date are read as text (object/str), not datetime,")
    r.line("  because mixed formats and impossible dates stop pandas converting them.")
    r.line("  They must be parsed explicitly during cleaning.")
