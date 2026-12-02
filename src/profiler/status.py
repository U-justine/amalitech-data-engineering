from collections import Counter

from src.config import VALID_STATUSES


# Section 7: account_status must be active, inactive or suspended.
def check_status(raw, r, issues):
    r.section("7. CATEGORICAL VALIDITY (account_status)")
    rows = []
    for value, count in Counter(raw["account_status"]).most_common():
        if value in VALID_STATUSES:
            verdict = "valid"
        elif value.strip().lower() in VALID_STATUSES:
            verdict = "fixable (case/whitespace)"
        else:
            verdict = "INVALID"
        rows.append([repr(value), count, verdict])
        if verdict != "valid":
            for i in raw.index[raw["account_status"] == value]:
                issues["non-standard account_status"].add(i)
    r.table(["value", "count", "verdict"], rows)
