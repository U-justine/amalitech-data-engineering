import re

from src.report_writer import Report, pct


# Build cleaning_log.txt: strategy, step counts, flags, re-validation and every change.
def cleaning_report(raw, cleaned, log, raw_results, clean_results):
    r = Report("Cleaning log", "Part 4: changes made to produce customers_cleaned.csv")

    r.section("Strategy")
    r.bullet("Fix a value when the right answer is clear: spaces, phone and date formats, name case, status spelling.")
    r.bullet("Recover a value from another column when possible: ids and names from the email.")
    r.bullet("Blank a value that is wrong and can't be fixed, instead of guessing it.")
    r.bullet("Keep every row (only a row with no id at all is dropped). Each changed row gets a dq_flags note and needs_review = True.")

    r.section("Steps")
    rows = []
    for number, (name, description, count) in enumerate(log.steps, start=1):
        rows.append([number, name, description, count])
    r.table(["#", "step", "what it does", "values changed"], rows, max_col_width=80)

    flagged = int(cleaned["needs_review"].sum())
    r.section("Result")
    r.kv("Rows in", len(raw))
    r.kv("Rows dropped", len(log.dropped))
    r.kv("Rows out", len(cleaned))
    r.kv("Values changed or removed", len(log.changes))
    r.kv("Rows flagged needs_review", f"{flagged} ({pct(flagged, len(cleaned))})")
    r.kv("Rows with no issues", f"{len(cleaned) - flagged} ({pct(len(cleaned) - flagged, len(cleaned))})")
    r.kv("Flagged rows as they arrived", "customers_rejected.csv")
    for line, cid, reason in log.dropped:
        r.bullet(f"dropped line {line} (id {cid}): {reason}")

    # Count how many rows carry each flag (ignoring the "_from_<id>" part).
    flag_counts = {}
    for flags in cleaned["dq_flags"]:
        for flag in flags.split(";"):
            if flag:
                flag = re.sub(r"_from_\d+$", "", flag)
                flag_counts[flag] = flag_counts.get(flag, 0) + 1
    r.section("Flags")
    r.table(["flag", "rows"], sorted(flag_counts.items(), key=lambda item: item[1], reverse=True))

    action_counts = {}
    for change in log.changes:
        key = (change["column"], change["action"])
        action_counts[key] = action_counts.get(key, 0) + 1
    r.section("Changes by type")
    r.table(["column", "action", "count"], [[c, a, n] for (c, a), n in sorted(action_counts.items())])

    r.section("Checked again after cleaning")
    raw_rows = raw_results["failures"]["line"].nunique()
    clean_rows = clean_results["failures"]["line"].nunique()
    r.kv("Raw: rule failures", f"{len(raw_results['failures'])} in {raw_rows} rows")
    r.kv("Cleaned: rule failures", f"{len(clean_results['failures'])} in {clean_rows} rows")
    if len(clean_results["failures"]) == 0:
        r.kv("Result", "PASS, every remaining value meets its rule")
    else:
        r.kv("Result", "FAIL, see validation_results.txt")

    r.section("Every change")
    rows = []
    for c in log.changes:
        rows.append([c["line"], c["customer_id"], c["column"], c["action"], c["before"], c["after"]])
    r.table(["line", "id", "column", "action", "before", "after"], rows, max_col_width=34)
    return r
