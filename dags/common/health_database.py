# Health checks for the databases: up, speed, connections, replication, disk.

from common import config, database
from common.health import CRITICAL, OK, WARNING, grade, result


# Check that the primary and the replica answer, and how fast.
def check_database_up():
    primary = database.ping("write")  # (is_up, milliseconds, error)
    replica = database.ping("read")
    primary_up = primary[0]

    # What a missing replica means depends on whether the primary is still up
    primary_down = CRITICAL, "new data is waiting safely in MinIO"
    if primary_up:
        replica_down = WARNING, "pipeline reads from the primary instead"
    else:
        replica_down = CRITICAL, "dashboards are unavailable"

    results = [
        speed_result("warehouse_primary", "primary", primary, primary_down),
        speed_result("warehouse_replica", "replica", replica, replica_down),
    ]
    return results, primary_up


# One result for one database: its speed when it is up, or what it means when it is down.
def speed_result(name, label, ping, when_down):
    is_up, ms, error = ping
    if is_up:
        return result(name, grade(ms, 250, 2000), f"{label} database up ({ms} ms)", ms)
    status, meaning = when_down
    return result(name, status, f"{label} database DOWN - {meaning} ({error})")


# Check inside the primary: connections, slow queries, replication, size, data problems.
def check_database_inside():
    with database.opened("write", attempts=1) as conn:
        # Run a query and return the first value of the first row
        def first_value(sql):
            return database.query(conn, sql)[0][0]

        database.create_tables(conn)  # make sure the history tables exist
        connections = float(
            first_value(
                "SELECT 100.0 * count(*) / current_setting('max_connections')::int "
                "FROM pg_stat_activity"
            )
        )
        long_queries = first_value("""
            SELECT count(*) FROM pg_stat_activity
            WHERE state = 'active' AND backend_type = 'client backend'
              AND now() - query_start > interval '5 minutes'
        """)
        blocked = first_value(
            "SELECT count(*) FROM pg_stat_activity WHERE wait_event_type = 'Lock'"
        )
        size_mb = float(first_value("SELECT pg_database_size(current_database()) / 1048576.0"))
        replicas, lag_bytes = database.query(
            conn,
            """
            SELECT count(*), COALESCE(MAX(pg_wal_lsn_diff(pg_current_wal_lsn(), replay_lsn)), 0)
            FROM pg_stat_replication
        """,
        )[0]
        slots = database.query(
            conn,
            """
            SELECT slot_name,
                   COALESCE(pg_wal_lsn_diff(pg_current_wal_lsn(), restart_lsn), 0),
                   wal_status
            FROM pg_replication_slots
        """,
        )
        growth_per_day, samples = database.query(
            conn,
            """
            SELECT regr_slope(value, EXTRACT(EPOCH FROM checked_at)) * 86400, count(*)
            FROM analytics.platform_health
            WHERE check_name = 'db_size_mb' AND checked_at > now() - interval '24 hours'
        """,
        )[0]
        critical_problems = first_value("""
            SELECT count(*) FROM analytics.data_anomalies
            WHERE severity = 'critical' AND detected_at > now() - interval '1 hour'
        """)

    results = [
        result(
            "connections_pct",
            grade(connections, 70, 90),
            f"{connections:.0f}% of connections in use",
            round(connections, 1),
        ),
        result(
            "long_running_queries",
            grade(long_queries, 1, 5),
            f"{long_queries} query(ies) running over 5 min",
            long_queries,
        ),
        result(
            "blocked_sessions",
            grade(blocked, 3, 10),
            f"{blocked} session(s) waiting on locks",
            blocked,
        ),
        result("db_size_mb", OK, f"warehouse is {size_mb:.1f} MB", round(size_mb, 2)),
        result(
            "critical_anomalies_1h",
            grade(critical_problems, 1),
            f"{critical_problems} critical data problem(s) in the last hour",
            critical_problems,
        ),
    ]

    # Is the replica keeping up with the primary?
    if replicas == 0:
        results.append(
            result("replication_lag_mb", WARNING, "no replica is copying from the primary")
        )
    else:
        lag_mb = float(lag_bytes) / 1048576
        results.append(
            result(
                "replication_lag_mb",
                grade(lag_mb, 16, 256),
                f"replica is {lag_mb:.1f} MB behind",
                round(lag_mb, 2),
            )
        )

    # How much data the primary keeps for the replica (too much can fill the disk)
    lost_slots = [slot[0] for slot in slots if slot[2] == "lost"]
    kept_mb = max([float(slot[1]) for slot in slots], default=0) / 1048576
    if lost_slots:
        message = f"replica slot {lost_slots} is lost - rebuild the replica"
        results.append(result("replication_slot_retained_mb", CRITICAL, message))
    else:
        message = f"{kept_mb:.0f} MB kept for the replica (limit 1024 MB)"
        status = grade(kept_mb, 256, 768)
        results.append(result("replication_slot_retained_mb", status, message, round(kept_mb, 1)))

    # At today's growth speed, how many days until the disk limit is reached?
    if growth_per_day and samples >= 5 and growth_per_day > 0:
        days_left = (config.DISK_LIMIT_GB * 1024 - size_mb) / float(growth_per_day)
        message = (
            f"growing {float(growth_per_day):.1f} MB/day - "
            f"{config.DISK_LIMIT_GB:g} GB reached in {days_left:.0f} days"
        )
        results.append(
            result(
                "disk_days_left",
                grade(days_left, 14, 3, lower_is_worse=True),
                message,
                round(days_left, 1),
            )
        )
    return results
