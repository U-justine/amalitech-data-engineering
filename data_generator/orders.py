# Makes fake customers and correct orders.

import random
import uuid
from datetime import datetime, timedelta, timezone

from catalog import CHANNELS, COUNTRIES, PAYMENT_METHODS, PRODUCTS, STATUSES


# Pick one item from a list of (item, weight). A bigger weight comes up more often.
def pick_weighted(choices):
    items = [item for item, weight in choices]
    weights = [weight for item, weight in choices]
    return random.choices(items, weights=weights, k=1)[0]


# Pick a country, using how often each one appears.
def pick_country():
    choices = [(name, weight) for name, (weight, _) in COUNTRIES.items()]
    return pick_weighted(choices)


# Make a list of fake customers with an id, name, email and country.
def make_customers(fake, count):
    customers = []
    for i in range(count):
        name = fake.name()
        email_name = name.lower().replace(" ", ".").replace("'", "")
        customers.append(
            {
                "customer_id": f"C{i + 1:05d}",
                "customer_name": name,
                "email": f"{email_name}@{fake.free_email_domain()}",
                "country": pick_country(),
            }
        )
    return customers


# Pick when the order happened. A "late" order is 3 to 10 days old.
def pick_order_time(days_back, late_rate):
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if random.random() < late_rate:
        return now - timedelta(days=random.uniform(3, 10))
    seconds_back = random.randint(0, max(1, int(days_back * 86_400)))
    return now - timedelta(seconds=seconds_back)


# Make an order id from `random`, so the same --seed always gives the same ids.
def make_order_id():
    return f"ORD-{uuid.UUID(int=random.getrandbits(128)).hex[:12].upper()}"


# Make one correct order.
def make_order(customers, days_back, late_rate=0.0):
    customer = random.choice(customers)
    product_id, product_name, category, price = random.choice(PRODUCTS)
    order_time = pick_order_time(days_back, late_rate)
    quantity = random.choices([1, 2, 3, 4, 5], weights=[55, 25, 10, 6, 4])[0]

    return {
        "order_id": make_order_id(),
        "order_date": order_time.strftime("%Y-%m-%d %H:%M:%S"),
        "customer_id": customer["customer_id"],
        "customer_name": customer["customer_name"],
        "email": customer["email"],
        "country": customer["country"],
        "product_id": product_id,
        "product_name": product_name,
        "category": category,
        "quantity": str(quantity),
        "unit_price": f"{price:.2f}",
        "discount": random.choice(["0", "0", "0", "0.05", "0.10", "0.15", "0.20"]),
        "payment_method": random.choice(PAYMENT_METHODS),
        "channel": random.choice(CHANNELS),
        "status": pick_weighted(STATUSES),
    }
