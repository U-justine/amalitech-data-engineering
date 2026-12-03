from src.report_writer import pct


# Section 9: roll everything up into one count of affected rows. Returns those rows.
def summarize(raw, r, issues):
    n = len(raw)

    # A row can have several issues, so collect them in a set to count each row once.
    affected = set()
    for rows in issues.values():
        affected.update(rows)

    r.section("Summary")
    r.kv("Rows with at least one issue", f"{len(affected)} of {n} ({pct(len(affected), n)})")
    r.kv("Clean rows", f"{n - len(affected)} ({pct(n - len(affected), n)})")
    r.line()

    table = []
    for name, rows in issues.items():
        if rows:
            table.append([name, len(rows)])
    table.sort(key=lambda row: row[1], reverse=True)  # most common issue first
    r.table(["issue", "rows affected"], table)
    return affected
