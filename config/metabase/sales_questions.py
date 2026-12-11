# The questions (charts) of the "Sales Performance" dashboard.
# Each one: name -> (chart type, SQL, chart settings, place (row, column, width, height))
SALES_QUESTIONS = {
    "Total Revenue": (
        "scalar",
        "SELECT total_revenue FROM analytics.v_kpis",
        {"column_settings": {'["name","total_revenue"]': {"prefix": "$", "decimals": 0}}},
        (0, 0, 5, 3),
    ),
    "Completed Orders": (
        "scalar",
        "SELECT completed_orders FROM analytics.v_kpis",
        {},
        (0, 5, 5, 3),
    ),
    "Unique Customers": (
        "scalar",
        "SELECT unique_customers FROM analytics.v_kpis",
        {},
        (0, 10, 5, 3),
    ),
    "Average Order Value": (
        "scalar",
        "SELECT avg_order_value FROM analytics.v_kpis",
        {"column_settings": {'["name","avg_order_value"]': {"prefix": "$", "decimals": 2}}},
        (0, 15, 5, 3),
    ),
    "Cancel / Refund Rate": (
        "scalar",
        "SELECT cancel_refund_rate_pct FROM analytics.v_kpis",
        {"column_settings": {'["name","cancel_refund_rate_pct"]': {"suffix": "%"}}},
        (0, 20, 4, 3),
    ),
    "Daily Revenue (last 90 days)": (
        "line",
        "SELECT order_date, revenue, orders FROM analytics.v_daily_sales "
        "WHERE order_date >= CURRENT_DATE - INTERVAL '90 days' ORDER BY order_date",
        {
            "graph.dimensions": ["order_date"],
            "graph.metrics": ["revenue"],
            "graph.x_axis.title_text": "Order date",
            "graph.y_axis.title_text": "Revenue ($)",
        },
        (3, 0, 24, 6),
    ),
    "Revenue by Category": (
        "bar",
        "SELECT category, ROUND(revenue, 2) AS revenue FROM analytics.v_sales_by_category "
        "ORDER BY revenue DESC",
        {"graph.dimensions": ["category"], "graph.metrics": ["revenue"]},
        (9, 0, 12, 6),
    ),
    "Revenue by Channel": (
        "pie",
        "SELECT channel, ROUND(revenue, 2) AS revenue FROM analytics.v_sales_by_channel "
        "ORDER BY revenue DESC",
        {"pie.dimension": "channel", "pie.metric": "revenue"},
        (9, 12, 12, 6),
    ),
    "Revenue by Country": (
        "row",
        "SELECT country, ROUND(revenue, 2) AS revenue FROM analytics.v_sales_by_country "
        "ORDER BY revenue DESC",
        {"graph.dimensions": ["country"], "graph.metrics": ["revenue"]},
        (15, 0, 12, 7),
    ),
    "Top 10 Products": (
        "table",
        "SELECT product_name, category, SUM(quantity) AS units, "
        "ROUND(SUM(net_amount), 2) AS revenue "
        "FROM analytics.fact_sales WHERE status = 'Completed' "
        "GROUP BY product_name, category ORDER BY revenue DESC LIMIT 10",
        {},
        (15, 12, 12, 7),
    ),
    "Monthly Revenue": (
        "bar",
        "SELECT DATE_TRUNC('month', order_date)::date AS month, ROUND(SUM(revenue), 2) AS revenue, "
        "SUM(orders) AS orders FROM analytics.v_daily_sales GROUP BY 1 ORDER BY 1",
        {"graph.dimensions": ["month"], "graph.metrics": ["revenue"]},
        (22, 0, 12, 6),
    ),
    "Pipeline Runs (latest files)": (
        "table",
        "SELECT file_key, status, rows_read, rows_loaded, rows_rejected, duplicates, rows_late, "
        "max_severity, processed_at FROM analytics.etl_file_log "
        "ORDER BY processed_at DESC LIMIT 20",
        {},
        (22, 12, 12, 6),
    ),
}
