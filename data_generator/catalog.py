# Fixed lists used to make the fake sales data.

# The columns of every CSV file
COLUMNS = [
    "order_id",
    "order_date",
    "customer_id",
    "customer_name",
    "email",
    "country",
    "product_id",
    "product_name",
    "category",
    "quantity",
    "unit_price",
    "discount",
    "payment_method",
    "channel",
    "status",
]

# The products we sell: category -> list of (name, price)
CATALOG = {
    "Electronics": [
        ("Wireless Earbuds", 59.99),
        ("4K Monitor", 329.00),
        ("Laptop Stand", 39.50),
        ("USB-C Hub", 45.00),
        ("Mechanical Keyboard", 119.00),
        ("Smartwatch", 199.00),
    ],
    "Home & Kitchen": [
        ("Coffee Grinder", 74.90),
        ("Chef Knife", 89.00),
        ("Air Fryer", 129.99),
        ("Water Filter", 34.95),
        ("Cast Iron Pan", 49.00),
    ],
    "Clothing": [
        ("Rain Jacket", 99.00),
        ("Running Shoes", 129.00),
        ("Wool Socks", 14.50),
        ("Denim Jeans", 69.00),
        ("Hoodie", 54.00),
    ],
    "Books": [
        ("Data Engineering Handbook", 44.99),
        ("SQL Pocket Guide", 24.99),
        ("Python Crash Course", 39.99),
        ("Statistics Primer", 29.99),
    ],
    "Sports": [
        ("Yoga Mat", 29.00),
        ("Dumbbell Set", 149.00),
        ("Bike Helmet", 64.00),
        ("Water Bottle", 19.99),
    ],
}

# Countries: (how often they appear, messy ways people write them)
COUNTRIES = {
    "United States": (30, ["usa", "US", "United States of America", " united states "]),
    "United Kingdom": (15, ["UK", "great britain", "united kingdom"]),
    "Germany": (12, ["germany", "GERMANY", "Deutschland"]),
    "France": (8, ["france"]),
    "Kenya": (7, ["kenya"]),
    "Nigeria": (7, ["nigeria"]),
    "South Africa": (6, ["south africa"]),
    "India": (8, ["india"]),
    "Brazil": (7, ["brazil"]),
}

PAYMENT_METHODS = ["credit_card", "paypal", "bank_transfer", "mobile_money", "debit_card"]
CHANNELS = ["web", "mobile app", "marketplace", "in-store"]

# Order status and how often it appears
STATUSES = [("Completed", 82), ("Pending", 6), ("Cancelled", 7), ("Refunded", 5)]

# Problems you can add on purpose with --anomaly
ANOMALIES = {
    "price_spike": "about 8% of orders cost 10 times too much (warning)",
    "bad_batch": "most rows are invalid (critical, the batch is quarantined)",
    "late_burst": "about 60% of orders are days old (critical, the batch is quarantined)",
    "schema_drift": "an unexpected extra column appears (warning)",
}


# Give each product an id: ("P0001", "Wireless Earbuds", "Electronics", 59.99)
def make_products():
    products = []
    for category, items in CATALOG.items():
        for name, price in items:
            product_id = f"P{len(products) + 1:04d}"
            products.append((product_id, name, category, price))
    return products


PRODUCTS = make_products()
