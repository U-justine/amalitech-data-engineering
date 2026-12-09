# Adds mistakes and problems to the orders on purpose, so the pipeline has work to do.

import random
from datetime import datetime

from catalog import COUNTRIES


# Small mistakes that the pipeline can fix. Each one happens with chance `rate`.
def add_small_mistakes(row, rate):
    if random.random() < rate:
        row["country"] = random.choice(COUNTRIES[row["country"]][1])  # "usa"
    if random.random() < rate:
        category = row["category"]
        row["category"] = random.choice([category.upper(), category.lower(), f"  {category} "])
    if random.random() < rate:
        row["unit_price"] = f"${float(row['unit_price']):,.2f}"  # "$1,299.00"
    if random.random() < rate:
        date = datetime.strptime(row["order_date"], "%Y-%m-%d %H:%M:%S")
        row["order_date"] = date.strftime("%Y/%m/%d")  # another date format
    if random.random() < rate:
        discount = float(row["discount"])
        if discount:
            row["discount"] = random.choice([f"{discount * 100:.0f}%", f"{discount * 100:.0f}"])
    if random.random() < rate:
        row["status"] = random.choice([row["status"].lower(), row["status"].upper()])
    if random.random() < rate:
        row["email"] = row["email"].upper()


# Big mistakes: these rows must be rejected. They happen 4 times less often.
def add_big_mistakes(row, rate):
    big_rate = rate / 4
    if random.random() < big_rate:
        row["customer_id"] = random.choice(["", "N/A"])
    if random.random() < big_rate:
        row["quantity"] = random.choice(["0", "-1", "two"])
    if random.random() < big_rate:
        row["order_date"] = random.choice(["not a date", ""])


# Return a copy of the order with mistakes added.
def add_mistakes(order, rate):
    row = dict(order)
    add_small_mistakes(row, rate)
    add_big_mistakes(row, rate)
    return row


# Make about 8% of the orders cost 10 times too much.
def add_price_spike(rows, count):
    for row in random.sample(rows, k=max(1, int(count * 0.08))):
        price = float(str(row["unit_price"]).replace("$", "").replace(",", ""))
        row["unit_price"] = f"{price * 10:.2f}"


# Add a column the pipeline does not expect.
def add_extra_column(rows):
    for row in rows:
        row["loyalty_tier"] = random.choice(["gold", "silver", "bronze"])


# Send about 3% of the orders twice, like a system that re-sends data.
def add_duplicates(rows, count):
    if count >= 10:
        rows += random.sample(rows, k=max(1, int(count * 0.03)))
