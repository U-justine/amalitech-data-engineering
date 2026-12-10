import csv
import io

import generate_sales as g
from common import cleaning


# Clean generated rows with the real cleaning code.
def clean(rows):
    return cleaning.clean_sales(cleaning.read_csv(g.to_csv(rows)), "gen.csv")


# The same seed gives the same orders.
def test_generator_is_reproducible_with_seed():
    a = g.generate_rows(50, seed=1, dirty_rate=0.1, days_back=30)
    b = g.generate_rows(50, seed=1, dirty_rate=0.1, days_back=30)
    assert [r["order_id"] for r in a] == [r["order_id"] for r in b]


# The generator writes exactly the columns the pipeline needs.
def test_generator_output_matches_pipeline_columns():
    data = g.to_csv(g.generate_rows(20, seed=3, dirty_rate=0.0, days_back=5))
    assert next(csv.reader(io.StringIO(data.decode()))) == cleaning.REQUIRED_COLUMNS


# Generated files have duplicates and bad rows, but most rows are good.
def test_generated_file_is_mostly_loadable():
    rows = g.generate_rows(1000, seed=42, dirty_rate=0.08, days_back=60)
    good, rejected, stats = clean(rows)
    assert stats["rows_read"] == len(rows)
    assert stats["duplicates"] > 0  # duplicates were injected
    assert stats["rows_rejected"] > 0  # broken rows were injected
    assert len(good) / len(rows) > 0.85
    assert good["order_id"].is_unique


# With no mistakes added, no row is rejected.
def test_clean_generation_has_no_rejects():
    _, rejected, _ = clean(g.generate_rows(300, seed=9, dirty_rate=0.0, days_back=10))
    assert rejected.empty
