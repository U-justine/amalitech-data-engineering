# Makes fake sales data and uploads it to MinIO as CSV files.
# Example: python generate_sales.py --files 3 --rows 500

import argparse
import random
import sys
from datetime import datetime, timezone

from faker import Faker

from catalog import ANOMALIES
from mistakes import add_duplicates, add_extra_column, add_mistakes, add_price_spike
from orders import make_customers, make_order
from output import save_locally, to_csv, upload


# Make all the rows of one file. `seed` gives the same data every time.
def generate_rows(count, seed=None, dirty_rate=0.08, days_back=1, late_rate=0.0, anomaly=None):
    if seed is not None:
        random.seed(seed)
        Faker.seed(seed)
    customers = make_customers(Faker(), max(20, count // 4))

    if anomaly == "bad_batch":
        dirty_rate = 1.6  # every small mistake, and a 40% chance of each big mistake
    if anomaly == "late_burst":
        late_rate = 0.6

    rows = []
    for _ in range(count):
        order = make_order(customers, days_back, late_rate)
        rows.append(add_mistakes(order, dirty_rate))

    if anomaly == "price_spike":
        add_price_spike(rows, count)
    if anomaly == "schema_drift":
        add_extra_column(rows)

    add_duplicates(rows, count)
    random.shuffle(rows)
    return rows


# Read the options typed on the command line.
def read_options(argv):
    parser = argparse.ArgumentParser(description="Make fake sales CSV files.")
    add = parser.add_argument
    add("--files", type=int, default=1, help="how many files")
    add("--rows", type=int, default=500, help="rows per file")
    add("--dirty-rate", type=float, default=0.08, help="chance of each small mistake")
    add("--days-back", type=float, default=None, help="spread orders over N days")
    add("--late-rate", type=float, default=0.02, help="share of late orders")
    add("--backfill", action="store_true", help="90 days of history")
    add("--anomaly", choices=sorted(ANOMALIES), help="add a problem on purpose")
    add("--seed", type=int, default=None, help="same number = same data")
    add("--local", metavar="FOLDER", help="save files here instead of MinIO")
    return parser.parse_args(argv)


# Make the files, then upload them (or save them with --local).
def main(argv=None):
    options = read_options(argv)

    # History files cover 90 days and have no late orders
    days_back = options.days_back
    if days_back is None:
        days_back = 90 if options.backfill else 1
    late_rate = 0.0 if options.backfill else options.late_rate

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    tag = f"_{options.anomaly}" if options.anomaly else ""
    files = {}
    for i in range(options.files):
        seed = None if options.seed is None else options.seed + i
        rows = generate_rows(
            options.rows, seed, options.dirty_rate, days_back, late_rate, options.anomaly
        )
        name = f"sales_{stamp}_{i + 1:02d}{tag}.csv"
        files[name] = to_csv(rows)

    if options.local:
        save_locally(files, options.local)
    else:
        upload(files, "backfill/" if options.backfill else "")
    return 0


if __name__ == "__main__":
    sys.exit(main())
