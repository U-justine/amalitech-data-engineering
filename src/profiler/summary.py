from src.report_writer import pct


# Section 9: roll everything up into one count of affected rows. Returns those rows.
def summarize(raw, r, issues):
    n = len(raw)
    affected = set().union(*issues.values()) if issues else set()
    r.section("9. SUMMARY")
    r.kv("Rows with at least one issue", f"{len(affected)} of {n} ({pct(len(affected), n)})")
    r.kv("Clean rows", f"{n - len(affected)} ({pct(n - len(affected), n)})")
    r.line()
    rows = sorted(([name, len(idx)] for name, idx in issues.items() if idx), key=lambda x: -x[1])
    r.table(["issue", "rows affected"], rows)
    return affected
