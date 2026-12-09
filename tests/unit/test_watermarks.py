from datetime import datetime, timedelta, timezone

import pandas as pd

from common import watermarks as wm

START = "2026-01-01T10:00:00+00:00"


# A time a number of minutes after START, as text.
def at(minutes):
    return (datetime.fromisoformat(START) + timedelta(minutes=minutes)).isoformat()


# The search for new files starts 10 minutes before the watermark.
def test_scan_starts_a_bit_before_the_watermark():
    assert wm.scan_from(None) is None
    assert wm.scan_from(START) == datetime.fromisoformat(START) - timedelta(minutes=10)


# The watermark moves to the newest file that worked.
def test_moves_to_newest_good_file():
    assert wm.next_ingest_watermark(START, [at(1), at(5)], []) == at(5)


# The watermark stops before a failed file, so it is tried again.
def test_never_skips_a_failed_file():
    new = wm.next_ingest_watermark(START, [at(1), at(5)], [at(3)])
    assert at(1) <= new < at(3)


# The watermark never goes back in time.
def test_never_moves_backwards():
    assert wm.next_ingest_watermark(START, [], [at(-30)]) == START
    assert wm.next_ingest_watermark(START, [], []) == START
    assert wm.next_ingest_watermark(None, [], []) is None


# Old orders are marked late, and the event watermark is newest order minus 48 hours.
def test_late_orders_and_event_watermark():
    times = pd.Series(pd.to_datetime(["2026-01-10 12:00", "2026-01-05 08:00", "2026-01-10 09:00"]))
    watermark = datetime(2026, 1, 8)
    assert wm.late_flags(times, watermark).tolist() == [False, True, False]
    assert wm.late_flags(times, None).tolist() == [False, False, False]
    assert wm.next_event_watermark(watermark, times) == datetime(2026, 1, 8, 12)  # newest - 48h
    assert wm.next_event_watermark(datetime(2026, 2, 1), times) == datetime(
        2026, 2, 1
    )  # never back


# Times from the database (with a time zone) work the same way.
def test_database_times_with_time_zone_work():
    times = pd.Series(pd.to_datetime(["2026-01-10 12:00"]))
    from_db = datetime(2026, 1, 9, tzinfo=timezone.utc)
    assert wm.late_flags(times, from_db).tolist() == [False]
    assert wm.next_event_watermark(from_db, times) == datetime(2026, 1, 9)
