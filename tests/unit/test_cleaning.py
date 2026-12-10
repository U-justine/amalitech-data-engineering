import pandas as pd
import pytest

from common import cleaning

GOOD_ROW = {
    "order_id": "ord-1", "order_date": "2024-05-01 10:00:00", "customer_id": "c00001",
    "customer_name": "jane DOE", "email": "Jane.Doe@Example.com", "country": "usa",
    "product_id": "p0001", "product_name": "Widget", "category": " electronics ",
    "quantity": "2", "unit_price": "$1,000.00", "discount": "10%",
    "payment_method": "credit_card", "channel": "web", "status": "complete",
}  # fmt: skip


# Clean a small table made of GOOD_ROW, with some values changed in each row.
def run(*changes):
    table = pd.DataFrame([{**GOOD_ROW, **c} for c in changes])
    return cleaning.clean_sales(table, "f.csv")


# A messy but valid row is tidied, and its amounts are calculated.
def test_tidies_text_and_calculates_amounts():
    good, rejected, stats = run({})
    row = good.iloc[0]
    assert rejected.empty and stats["rows_clean"] == 1
    assert row["order_id"] == "ORD-1"
    assert row["customer_name"] == "Jane Doe"
    assert row["email"] == "jane.doe@example.com"
    assert row["country"] == "United States"
    assert row["category"] == "Electronics"
    assert row["payment_method"] == "Credit Card"
    assert row["status"] == "Completed"
    assert row["unit_price"] == 1000.00
    assert row["discount"] == pytest.approx(0.10)
    assert row["gross_amount"] == 2000.00
    assert row["net_amount"] == 1800.00
    assert str(row["order_date"]) == "2024-05-01"
    assert list(good.columns) == cleaning.CLEAN_COLUMNS


# 0.15, '15%', '15' and empty are all read correctly.
@pytest.mark.parametrize("raw, expected", [("0.15", 0.15), ("15%", 0.15), ("15", 0.15), ("", 0.0)])
def test_discount_formats(raw, expected):
    good, _, _ = run({"discount": raw})
    assert good.iloc[0]["discount"] == pytest.approx(expected)


# Dates like 2024/05/03 are read correctly.
def test_slash_dates():
    good, _, _ = run({"order_date": "2024/05/03"})
    assert str(good.iloc[0]["order_date"]) == "2024-05-03"


# Each kind of bad row is rejected with the right reason.
@pytest.mark.parametrize(
    "change, reason",
    [
        ({"customer_id": "N/A"}, "missing_customer_id"),
        ({"order_id": ""}, "missing_order_id"),
        ({"quantity": "0"}, "invalid_quantity"),
        ({"quantity": "-3"}, "invalid_quantity"),
        ({"quantity": "two"}, "invalid_quantity"),
        ({"quantity": "1.5"}, "invalid_quantity"),
        ({"order_date": "not a date"}, "invalid_date"),
        ({"unit_price": "-5"}, "invalid_price"),
        ({"status": "lost"}, "invalid_status"),
    ],
)
def test_bad_rows_are_rejected_with_a_reason(change, reason):
    good, rejected, stats = run({"order_id": "good"}, {"order_id": "bad", **change})
    assert len(good) == 1 and len(rejected) == 1
    assert rejected.iloc[0]["reject_reason"] == reason
    assert stats["reject_reasons"] == {reason: 1}


# When an order appears twice, the newest one is kept.
def test_duplicates_keep_the_newest():
    good, _, stats = run(
        {"order_id": "A", "order_date": "2024-01-01 00:00:00", "quantity": "1"},
        {"order_id": "a", "order_date": "2024-01-02 00:00:00", "quantity": "3"},
        {"order_id": "B"},
    )
    assert stats["duplicates"] == 1 and len(good) == 2
    assert good.set_index("order_id").loc["A", "quantity"] == 3


# A file without a required column is refused.
def test_missing_column_means_bad_file():
    with pytest.raises(cleaning.BadFileError, match="unit_price"):
        cleaning.clean_sales(pd.DataFrame([GOOD_ROW]).drop(columns=["unit_price"]), "f.csv")


# Unexpected extra columns are reported.
def test_extra_columns_are_reported():
    table = pd.DataFrame([{**GOOD_ROW, "loyalty_tier": "gold"}])
    _, _, stats = cleaning.clean_sales(table, "f.csv")
    assert stats["extra_columns"] == ["loyalty_tier"]


# Column names like 'Order ID' become 'order_id'.
def test_read_csv_makes_snake_case_headers():
    assert list(cleaning.read_csv(b"Order ID,Unit Price\nX,1\n").columns) == [
        "order_id",
        "unit_price",
    ]
