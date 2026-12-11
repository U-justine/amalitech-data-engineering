# The questions (charts) of the "Platform Health" dashboard.

# SQL templates used by the health questions below
LATEST_VALUE_SQL = (
    "SELECT {expr} FROM analytics.platform_health WHERE check_name = '{name}' "
    "ORDER BY checked_at DESC LIMIT 1"
)
HISTORY_SQL = (
    "SELECT checked_at, value FROM analytics.platform_health WHERE check_name = '{name}' "
    "AND checked_at > now() - interval '24 hours' ORDER BY checked_at"
)

HEALTH_QUESTIONS = {
    "Platform Status (latest check results)": (
        "table",
        "SELECT check_name, status, value, message, checked_at "
        "FROM analytics.v_platform_health_latest "
        "ORDER BY CASE status WHEN 'critical' THEN 0 WHEN 'warning' THEN 1 ELSE 2 END, check_name",
        {},
        (0, 0, 24, 8),
    ),
    "Minutes Since Last Load": (
        "scalar",
        "SELECT ROUND(minutes_since_last_load::numeric, 1) FROM analytics.v_pipeline_freshness",
        {},
        (8, 0, 6, 3),
    ),
    "Outbox Backlog (batches waiting)": (
        "scalar",
        LATEST_VALUE_SQL.format(
            expr="COALESCE((details->>'batches')::int, 0)", name="outbox_backlog_min"
        ),
        {},
        (8, 6, 6, 3),
    ),
    "Replication Lag (MB)": (
        "scalar",
        LATEST_VALUE_SQL.format(expr="value", name="replication_lag_mb"),
        {},
        (8, 12, 6, 3),
    ),
    "Anomalies (last 24h)": (
        "scalar",
        "SELECT COUNT(*) FROM analytics.data_anomalies "
        "WHERE detected_at > now() - interval '24 hours'",
        {},
        (8, 18, 6, 3),
    ),
    "Anomalies per Day by Severity": (
        "bar",
        "SELECT detected_at::date AS day, severity, COUNT(*) AS anomalies "
        "FROM analytics.data_anomalies "
        "WHERE detected_at > now() - interval '30 days' GROUP BY 1, 2 ORDER BY 1",
        {
            "graph.dimensions": ["day", "severity"],
            "graph.metrics": ["anomalies"],
            "stackable.stack_type": "stacked",
        },
        (11, 0, 12, 6),
    ),
    "Late-Arriving Orders per Day": (
        "line",
        "SELECT order_date, late_orders FROM analytics.agg_daily_sales "
        "WHERE order_date >= CURRENT_DATE - 30 ORDER BY order_date",
        {"graph.dimensions": ["order_date"], "graph.metrics": ["late_orders"]},
        (11, 12, 12, 6),
    ),
    "Recent Anomalies": (
        "table",
        "SELECT detected_at, severity, check_name, action, file_key, message "
        "FROM analytics.data_anomalies "
        "ORDER BY detected_at DESC LIMIT 50",
        {},
        (17, 0, 24, 7),
    ),
    "Warehouse Latency, ms (24h)": (
        "line",
        HISTORY_SQL.format(name="warehouse_primary"),
        {"graph.dimensions": ["checked_at"], "graph.metrics": ["value"]},
        (24, 0, 12, 6),
    ),
    "Freshness SLA Used, % (24h)": (
        "line",
        HISTORY_SQL.format(name="data_freshness_pct"),
        {"graph.dimensions": ["checked_at"], "graph.metrics": ["value"]},
        (24, 12, 12, 6),
    ),
}
