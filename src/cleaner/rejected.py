"""Builds the list of rows that had problems, with their values as they arrived."""

from src.utils import line_number


# Return every flagged row with its raw values and the reasons, so it can be checked at the source.
def rejected_rows(raw, cleaned):
    flagged = cleaned[cleaned["needs_review"].astype(bool)]
    rows = raw.loc[flagged.index].copy()
    rows.insert(0, "line", [line_number(i) for i in rows.index])
    rows.insert(2, "cleaned_customer_id", flagged["customer_id"])
    rows["dq_flags"] = flagged["dq_flags"]
    return rows
