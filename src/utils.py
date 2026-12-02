"""Small helpers shared by several modules."""

import math
import re
from datetime import date, datetime

from src.config import DATE_INPUT_FORMATS, PLACEHOLDER_VALUES


# True for None/NaN, blank or whitespace-only strings, and placeholders like 'N/A'.
def is_missing(value) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    text = str(value).strip()
    return text == "" or text.lower() in PLACEHOLDER_VALUES


# True for placeholders like 'N/A', but not for blank or whitespace-only strings.
def is_placeholder(value) -> bool:
    return isinstance(value, str) and value.strip().lower() in PLACEHOLDER_VALUES


# Parse a date in any accepted format. Returns (date, format used),
# or (None, None) if it's missing or not a real date, e.g. 2024-02-30.
def parse_date(value):
    if is_missing(value):
        return None, None
    text = str(value).strip()
    for fmt in DATE_INPUT_FORMATS:
        try:
            return datetime.strptime(text, fmt).date(), fmt
        except ValueError:
            continue
    return None, None


# Parse a date in the ISO format YYYY-MM-DD, returning None if it cannot be parsed.
def parse_iso_date(value):
    try:
        return datetime.strptime(str(value).strip(), "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return None


# Age in full years on a given date, counting whether the birthday has passed yet.
def age_in_years(born: date, on: date) -> int:
    return on.year - born.year - ((on.month, on.day) < (born.month, born.day))


# Normalize a phone number to XXX-XXX-XXXX. Returns None if it can't be a real
# 10-digit number (letters, wrong length, or one repeated digit like 000-000-0000).
def normalize_phone(value):
    if is_missing(value):
        return None
    text = str(value).strip()
    if re.search(r"[A-Za-z]", text):
        return None
    digits = re.sub(r"\D", "", text)
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    if len(digits) != 10 or len(set(digits)) == 1:
        return None
    return f"{digits[:3]}-{digits[3:6]}-{digits[6:]}"


# Parse a number, returning None if it is missing or not numeric.
def to_float(value):
    if is_missing(value):
        return None
    try:
        number = float(str(value).strip())
    except ValueError:
        return None
    return None if math.isnan(number) else number


# CSV line number for a DataFrame row. Line 1 is the header, so row 0 is line 2.
def line_number(index: int) -> int:
    return int(index) + 2


# Describe a value's format: digits become 9 and letters become A,
# e.g. "(555) 123-4567" -> "(999) 999-9999". Used to group phone formats.
def shape_of(value: str) -> str:
    return re.sub(r"[A-Za-z]", "A", re.sub(r"\d", "9", str(value)))
