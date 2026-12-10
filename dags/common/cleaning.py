# Cleaning rules for the raw sales files.

import io

import pandas as pd

# Columns every raw file must have
REQUIRED_COLUMNS = [
    "order_id", "order_date", "customer_id", "customer_name", "email", "country",
    "product_id", "product_name", "category", "quantity", "unit_price", "discount",
    "payment_method", "channel", "status",
]  # fmt: skip

# Columns of a clean row, in the same order as the database table
CLEAN_COLUMNS = [
    "order_id", "order_ts", "order_date", "customer_id", "customer_name", "email", "country",
    "product_id", "product_name", "category", "quantity", "unit_price", "discount",
    "gross_amount", "net_amount", "payment_method", "channel", "status", "source_file",
]  # fmt: skip

# Different spellings of the same country, all turned into one name
COUNTRY_NAMES = {
    "us": "United States", "usa": "United States", "united states": "United States",
    "united states of america": "United States",
    "uk": "United Kingdom", "great britain": "United Kingdom", "united kingdom": "United Kingdom",
    "deutschland": "Germany",
}  # fmt: skip

# Different spellings of the same order status
STATUS_NAMES = {
    "complete": "Completed", "completed": "Completed", "done": "Completed",
    "pending": "Pending",
    "cancelled": "Cancelled", "canceled": "Cancelled",
    "refunded": "Refunded",
}  # fmt: skip

# Words that mean "no value"
EMPTY_WORDS = ["", "NA", "N/A", "NULL", "NONE", "-"]


# Raised when a whole file cannot be used, for example when a column is missing.
class BadFileError(ValueError):
    pass


# Turn the bytes of a CSV file into a table. Every value is kept as text.
def read_csv(data):
    table = pd.read_csv(io.BytesIO(data), dtype=str, keep_default_na=False)
    table.columns = [name.strip().lower().replace(" ", "_") for name in table.columns]
    return table


# Clean a text column: remove extra spaces and turn "N/A", "null"... into empty.
def tidy_text(column):
    text = column.astype("string").str.strip()
    text = text.str.replace(r"\s+", " ", regex=True)
    is_empty_word = text.str.upper().isin(EMPTY_WORDS)
    return text.mask(is_empty_word)


# Turn text into a number. Anything that is not a number becomes empty (NaN).
def to_number(column):
    digits_only = column.astype(str).str.replace(r"[^0-9.\-]", "", regex=True)
    return pd.to_numeric(digits_only, errors="coerce")


# Turn a discount into a share between 0 and 1. Empty means no discount.
def to_discount(column):
    number = to_number(column)
    is_percent = column.astype(str).str.strip().str.endswith("%") | (number > 1)
    number = number.where(~is_percent, number / 100)
    return number.fillna(0.0)


# Find the reason each row is bad. A row gets the FIRST rule it breaks.
def find_reject_reasons(df):
    rules = [
        ("missing_order_id", df["order_id"].isna()),
        ("missing_customer_id", df["customer_id"].isna()),
        ("missing_product_id", df["product_id"].isna()),
        ("invalid_date", df["order_ts"].isna()),
        ("invalid_quantity", ~(df["quantity"] > 0) | (df["quantity"] % 1 != 0)),
        ("invalid_price", ~(df["unit_price"] >= 0)),
        ("invalid_discount", (df["discount"] < 0) | (df["discount"] > 1)),
        ("invalid_status", df["status"].isna()),
    ]
    reason = pd.Series(None, index=df.index, dtype="object")
    for name, is_broken in rules:
        still_good = reason.isna()
        reason[still_good & is_broken.fillna(True)] = name
    return reason


# Clean one raw sales table. This is the main function of this file.
def clean_sales(raw, source_file):
    # 1. Check that the file has all the columns we need
    missing = [c for c in REQUIRED_COLUMNS if c not in raw.columns]
    if missing:
        raise BadFileError(f"{source_file}: missing columns {missing}")

    df = raw[REQUIRED_COLUMNS].copy()

    # 2. Tidy the text
    for column in REQUIRED_COLUMNS:
        df[column] = tidy_text(df[column])
    for column in ["order_id", "customer_id", "product_id"]:
        df[column] = df[column].str.upper()
    df["email"] = df["email"].str.lower()
    df["customer_name"] = df["customer_name"].str.title()
    df["country"] = df["country"].str.lower().map(COUNTRY_NAMES).fillna(df["country"].str.title())
    df["category"] = df["category"].str.title()
    df["payment_method"] = df["payment_method"].str.replace("_", " ").str.title()
    df["channel"] = df["channel"].str.title()
    df["status"] = df["status"].str.lower().map(STATUS_NAMES)

    # 3. Turn text into numbers and dates
    df["order_ts"] = pd.to_datetime(df["order_date"], errors="coerce", format="mixed")
    df["quantity"] = to_number(df["quantity"])
    df["unit_price"] = to_number(df["unit_price"])
    df["discount"] = to_discount(df["discount"])

    # 4. Split good rows and bad rows
    reason = find_reject_reasons(df)
    rejected = raw[reason.notna()].copy()
    rejected["reject_reason"] = reason[reason.notna()]
    good = df[reason.isna()].copy()

    # 5. Remove duplicates: if the same order appears twice, keep the newest one
    rows_before = len(good)
    good = good.sort_values("order_ts").drop_duplicates("order_id", keep="last")
    duplicates = rows_before - len(good)

    # 6. Calculate the amounts and fill the last columns
    good["quantity"] = good["quantity"].astype(int)
    good["unit_price"] = good["unit_price"].round(2)
    good["discount"] = good["discount"].round(4)
    good["gross_amount"] = (good["quantity"] * good["unit_price"]).round(2)
    good["net_amount"] = (good["gross_amount"] * (1 - good["discount"])).round(2)
    good["order_date"] = good["order_ts"].dt.date
    good["country"] = good["country"].fillna("Unknown")
    good["category"] = good["category"].fillna("Uncategorised")
    good["source_file"] = source_file
    good = good[CLEAN_COLUMNS].sort_values("order_id").reset_index(drop=True)

    # 7. Count what happened
    reason_counts = rejected["reject_reason"].value_counts()
    stats = {
        "rows_read": len(raw),
        "rows_clean": len(good),
        "rows_rejected": len(rejected),
        "duplicates": duplicates,
        "reject_reasons": {str(name): int(count) for name, count in reason_counts.items()},
        "extra_columns": sorted(set(raw.columns) - set(REQUIRED_COLUMNS)),
    }
    return good, rejected.reset_index(drop=True), stats
