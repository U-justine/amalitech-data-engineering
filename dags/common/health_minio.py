# Health checks for MinIO: is it reachable, and are files waiting too long?

from datetime import datetime

from common import config, storage, watermarks
from common.health import CRITICAL, OK, grade, minutes_ago, result


# Check MinIO: is it reachable, and are files waiting too long anywhere?
def check_minio():
    try:
        storage.make_bucket()  # a brand-new platform has no bucket yet, that is not an error
        incoming = [f for f in storage.list_files(config.INCOMING) if f["key"].endswith(".csv")]
        outbox = [f for f in storage.list_files(config.OUTBOX) if f["key"].endswith(".json")]
        quarantine = [
            f for f in storage.list_files(config.QUARANTINE) if f["key"].endswith(".json")
        ]
        watermark = watermarks.ingest_watermark()
    except Exception as error:
        return [result("minio", CRITICAL, f"MinIO unreachable: {error}")]

    quarantined_today = [f for f in quarantine if minutes_ago(f["modified"]) < 24 * 60]
    oldest_incoming = max([minutes_ago(f["modified"]) for f in incoming], default=0)
    oldest_outbox = max([minutes_ago(f["modified"]) for f in outbox], default=0)

    # How much of the freshness time limit the oldest waiting data has used
    sla_used = 100 * max(oldest_incoming, oldest_outbox) / config.FRESHNESS_SLA_MINUTES

    # Files that are older than the watermark but were never picked up
    scan_start = watermarks.scan_from(watermark)
    stuck = [
        f["key"]
        for f in incoming
        if scan_start and datetime.fromisoformat(f["modified"]) <= scan_start
    ]

    outbox_message = (
        f"{len(outbox)} batch(es) waiting for the database, oldest {oldest_outbox:.0f} min"
    )
    if outbox:
        outbox_message += " (safely stored in MinIO)"

    return [
        result("minio", OK, "MinIO reachable"),
        result(
            "incoming_backlog_min",
            grade(oldest_incoming, 10, 30),
            f"{len(incoming)} raw file(s) waiting, oldest {oldest_incoming:.0f} min",
            round(oldest_incoming, 1),
            {"files": len(incoming)},
        ),
        result(
            "outbox_backlog_min",
            grade(oldest_outbox, 10, config.FRESHNESS_SLA_MINUTES),
            outbox_message,
            round(oldest_outbox, 1),
            {"batches": len(outbox)},
        ),
        result(
            "data_freshness_pct",
            grade(sla_used, 50, 100),
            f"oldest unloaded data has used {sla_used:.0f}% of the "
            f"{config.FRESHNESS_SLA_MINUTES:.0f}-minute SLA",
            round(sla_used, 1),
        ),
        result(
            "stuck_files",
            grade(len(stuck), 1),
            f"{len(stuck)} file(s) were skipped by the watermark",
            len(stuck),
            {"files": stuck[:10]},
        ),
        result(
            "quarantined_batches_24h",
            grade(len(quarantined_today), 1),
            f"{len(quarantined_today)} batch(es) quarantined in the last 24h",
            len(quarantined_today),
        ),
    ]
