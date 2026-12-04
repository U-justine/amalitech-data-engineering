from datetime import date

import pytest

from src.utils import is_missing, normalize_phone, parse_date


# Phones in any format become XXX-XXX-XXXX, and fake ones are rejected.
@pytest.mark.parametrize("raw, expected", [
    ("555-123-4567", "555-123-4567"),
    ("(796) 800-5240", "796-800-5240"),
    ("525.663.5455", "525-663-5455"),
    ("+1-466-378-1509", "466-378-1509"),
    ("555-CALL-NOW", None),
    ("12345", None),
    ("000-000-0000000", None),
    ("000-000-0000", None),
    ("", None),
])
def test_normalize_phone(raw, expected):
    assert normalize_phone(raw) == expected


# Dates in different formats are read, and impossible ones are rejected.
@pytest.mark.parametrize("raw, expected", [
    ("1985-03-15", date(1985, 3, 15)),
    ("March 25, 1972", date(1972, 3, 25)),
    ("12/18/1995", date(1995, 12, 18)),
    ("21-04-1964", date(1964, 4, 21)),
    ("2024-02-30", None),
    ("1990-13-05", None),
    ("13/40/2026", None),
    ("not-a-date", None),
])
def test_parse_date(raw, expected):
    assert parse_date(raw)[0] == expected


# Blanks, spaces and placeholders like N/A count as missing.
@pytest.mark.parametrize("value", [None, "", "   ", "N/A", "null", float("nan")])
def test_is_missing_true(value):
    assert is_missing(value)


# A real value, even a bad one like 1 A St, is not missing.
def test_is_missing_false():
    assert not is_missing("1 A St")
