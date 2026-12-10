# Data checks (anomaly detection). They run on each cleaned batch BEFORE it is loaded.

import pandas as pd

from common import config

INFO = "info"
WARNING = "warning"
CRITICAL = "critical"
SEVERITY_ORDER = {None: -1, INFO: 0, WARNING: 1, CRITICAL: 2}


# Make one problem record.
def problem(check, severity, message):
    return {"check": check, "severity": severity, "message": message}


# Return the most serious severity in a list of problems (None if there are none).
def worst(problems):
    severities = [p["severity"] for p in problems]
    return max(severities, key=SEVERITY_ORDER.get, default=None)


# How unusual is a number compared with past numbers?
def unusual_score(value, past_values):
    if len(past_values) < 5:
        return None
    past = pd.Series(past_values, dtype=float)
    median = past.median()
    typical_distance = (past - median).abs().median()
    if typical_distance == 0:
        typical_distance = max(abs(median) * 0.05, 1.0)
    return 0.6745 * (value - median) / typical_distance


# Compare a share (for example 0.25 = 25%) with the warning and critical limits.
def check_share(check, share, warning_at, critical_at, what):
    message = f"{share:.1%} of rows {what}"
    if critical_at is not None and share >= critical_at:
        return problem(check, CRITICAL, message)
    if share >= warning_at:
        return problem(check, WARNING, message)
    return None


# Look for strange prices: 3 times higher or lower than the product's usual price.
def check_prices(clean, usual_prices):
    usual = clean["product_id"].map(usual_prices)
    # New product with no history: compare with its median price in this batch
    usual = usual.fillna(clean.groupby("product_id")["unit_price"].transform("median"))
    ratio = clean["unit_price"] / usual
    strange = (ratio > config.PRICE_FACTOR) | (ratio < 1 / config.PRICE_FACTOR)
    count = int(strange.sum())
    if count == 0:
        return None
    severity = CRITICAL if count / len(clean) >= config.PRICE_CRITICAL_SHARE else WARNING
    return problem("price_outlier", severity, f"{count} order(s) priced over 3x away from normal")


# Run every check on one batch. This is the main function of this file.
def check_batch(clean, stats, history, is_backfill=False):
    found = []
    rows_read = max(stats.get("rows_read", 0), 1)

    # Too many invalid rows?
    reject_share = stats.get("rows_rejected", 0) / rows_read
    found.append(
        check_share(
            "reject_rate",
            reject_share,
            config.REJECT_WARNING,
            config.REJECT_CRITICAL,
            "failed validation",
        )
    )

    # Too many duplicates?
    duplicate_share = stats.get("duplicates", 0) / rows_read
    found.append(
        check_share(
            "duplicate_rate", duplicate_share, config.DUPLICATE_WARNING, None, "were duplicates"
        )
    )

    # Too many late orders? (old history files are never "late")
    if len(clean) > 0 and not is_backfill:
        late_share = clean["is_late"].mean()
        found.append(
            check_share(
                "late_arrival_rate",
                late_share,
                config.LATE_WARNING,
                config.LATE_CRITICAL,
                "are late arrivals",
            )
        )

    # Is the file much bigger or smaller than usual?
    score = unusual_score(rows_read, history["file_sizes"])
    if score is not None and abs(score) >= config.UNUSUAL_SCORE:
        typical = pd.Series(history["file_sizes"]).median()
        found.append(problem("volume", WARNING, f"{rows_read} rows, usually about {typical:.0f}"))

    if len(clean) > 0:
        # Strange prices?
        found.append(check_prices(clean, history["usual_prices"]))

        # Columns that are mostly empty?
        for column in ["email", "channel", "payment_method"]:
            empty_share = clean[column].isna().mean()
            if empty_share >= config.EMPTY_FIELD_WARNING:
                found.append(
                    problem("null_rate", WARNING, f"{empty_share:.0%} of '{column}' is empty")
                )

        # Categories or countries never seen before? (just for information)
        for column, known in [
            ("category", history["categories"]),
            ("country", history["countries"]),
        ]:
            if known:
                new_values = sorted(set(clean[column].dropna()) - set(known))
                if new_values:
                    found.append(problem("new_dimension", INFO, f"new {column}: {new_values}"))

    # Unexpected new columns in the file?
    if stats.get("extra_columns"):
        found.append(
            problem("schema_drift", WARNING, f"unexpected column(s): {stats['extra_columns']}")
        )

    # Keep only real problems (remove the None values)
    return [p for p in found if p is not None]


# Check if the latest day's revenue is unusual compared with the 14 days before it.
def revenue_check(daily):
    if len(daily) < 6:
        return None
    latest = daily.iloc[-1]
    latest_revenue = float(latest["revenue"])
    past_revenue = daily["revenue"].iloc[-15:-1].astype(float).tolist()
    score = unusual_score(latest_revenue, past_revenue)
    if score is None or abs(score) < config.UNUSUAL_SCORE:
        return None
    typical = pd.Series(past_revenue).median()
    word = "drop" if score < 0 else "spike"
    message = (
        f"revenue {word} on {latest['order_date']}: {latest_revenue:,.2f} (usually {typical:,.2f})"
    )
    return problem("daily_revenue", WARNING, message)
