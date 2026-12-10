import pandas as pd

import generate_sales as g
from common import checks, cleaning

NO_HISTORY = {"file_sizes": [], "usual_prices": {}, "categories": [], "countries": []}


# Make a cleaned batch with the data generator (optionally with a problem added).
def batch(anomaly=None, rows=400, seed=1):
    raw = cleaning.read_csv(
        g.to_csv(g.generate_rows(rows, seed=seed, dirty_rate=0.05, anomaly=anomaly))
    )
    good, _, stats = cleaning.clean_sales(raw, "f.csv")
    good["is_late"] = False
    return good, stats


# Make a 'normal' history from a batch.
def history_from(good):
    return {
        "file_sizes": [400, 410, 395, 405, 398, 402],
        "usual_prices": good.groupby("product_id")["unit_price"].median().to_dict(),
        "categories": list(good["category"].unique()),
        "countries": list(good["country"].unique()),
    }


# Turn a list of problems into {check: severity}, easy to test.
def found(problems):
    return {p["check"]: p["severity"] for p in problems}


# A normal batch has no warnings.
def test_normal_batch_has_no_problems():
    good, stats = batch()
    assert checks.worst(checks.check_batch(good, stats, history_from(good))) in (None, checks.INFO)


# A batch with many invalid rows is critical.
def test_bad_batch_is_critical():
    good, stats = batch("bad_batch")
    assert found(checks.check_batch(good, stats, NO_HISTORY))["reject_rate"] == checks.CRITICAL


# Prices 10 times too high give a warning.
def test_price_spike():
    normal, _ = batch(seed=2)
    good, stats = batch("price_spike", seed=3)
    assert (
        found(checks.check_batch(good, stats, history_from(normal)))["price_outlier"]
        == checks.WARNING
    )


# An extra column gives a warning.
def test_schema_drift():
    good, stats = batch("schema_drift")
    assert found(checks.check_batch(good, stats, NO_HISTORY))["schema_drift"] == checks.WARNING


# 60% late orders is critical.
def test_many_late_orders_is_critical():
    good, stats = batch()
    good["is_late"] = [i % 10 < 6 for i in range(len(good))]  # 60% late
    assert (
        found(checks.check_batch(good, stats, NO_HISTORY))["late_arrival_rate"] == checks.CRITICAL
    )


# History files are never checked for late orders.
def test_backfill_is_never_late():
    good, stats = batch()
    good["is_late"] = True
    assert "late_arrival_rate" not in found(
        checks.check_batch(good, stats, NO_HISTORY, is_backfill=True)
    )


# A file 10 times bigger than usual gives a warning.
def test_volume_spike():
    good, stats = batch()
    stats["rows_read"] = 5000
    history = {**NO_HISTORY, "file_sizes": [400, 410, 395, 405, 398, 402]}
    assert found(checks.check_batch(good, stats, history))["volume"] == checks.WARNING


# A new category is reported as info.
def test_new_category_is_info():
    good, stats = batch()
    history = {**NO_HISTORY, "categories": ["Books"], "countries": ["Kenya"]}
    assert found(checks.check_batch(good, stats, history))["new_dimension"] == checks.INFO


# The unusual score needs 5 past values and spots a far-away number.
def test_unusual_score():
    assert checks.unusual_score(10, [1, 2]) is None
    assert abs(checks.unusual_score(100, [10, 11, 9, 10, 10, 12])) > 3.5


# A big revenue drop is found, a normal day is not.
def test_revenue_drop_and_normal_day():
    days = pd.date_range("2026-01-01", periods=15).date
    normal = [1000 + (i % 3) * 20 for i in range(14)]
    drop = checks.revenue_check(pd.DataFrame({"order_date": days, "revenue": normal + [150]}))
    assert drop and "drop" in drop["message"]
    assert (
        checks.revenue_check(pd.DataFrame({"order_date": days, "revenue": normal + [1010]})) is None
    )
