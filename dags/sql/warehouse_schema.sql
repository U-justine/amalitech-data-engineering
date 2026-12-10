-- Tables and views of the warehouse.
-- Safe to run many times: IF NOT EXISTS and OR REPLACE skip what already exists.

CREATE SCHEMA IF NOT EXISTS analytics;

-- One row per order (the cleaned sales data)
CREATE TABLE IF NOT EXISTS analytics.fact_sales (
    order_id        TEXT PRIMARY KEY,
    order_ts        TIMESTAMP      NOT NULL,
    order_date      DATE           NOT NULL,
    customer_id     TEXT           NOT NULL,
    customer_name   TEXT,
    email           TEXT,
    country         TEXT           NOT NULL,
    product_id      TEXT           NOT NULL,
    product_name    TEXT,
    category        TEXT           NOT NULL,
    quantity        INTEGER        NOT NULL CHECK (quantity > 0),
    unit_price      NUMERIC(12, 2) NOT NULL CHECK (unit_price >= 0),
    discount        NUMERIC(5, 4)  NOT NULL CHECK (discount BETWEEN 0 AND 1),
    gross_amount    NUMERIC(14, 2) NOT NULL,
    net_amount      NUMERIC(14, 2) NOT NULL,
    payment_method  TEXT,
    channel         TEXT,
    status          TEXT           NOT NULL,
    source_file     TEXT           NOT NULL,
    is_late         BOOLEAN        NOT NULL DEFAULT false,   -- arrived after the event-time watermark
    loaded_at       TIMESTAMPTZ    NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_fact_sales_order_date ON analytics.fact_sales (order_date);
CREATE INDEX IF NOT EXISTS ix_fact_sales_loaded_at  ON analytics.fact_sales (loaded_at);

-- One row per raw file the pipeline handled
CREATE TABLE IF NOT EXISTS analytics.etl_file_log (
    file_key       TEXT PRIMARY KEY,
    etag           TEXT,
    status         TEXT        NOT NULL,          -- 'loaded' or 'quarantined'
    rows_read      INTEGER     NOT NULL,
    rows_loaded    INTEGER     NOT NULL,
    rows_rejected  INTEGER     NOT NULL,
    duplicates     INTEGER     NOT NULL,
    rows_late      INTEGER     NOT NULL DEFAULT 0,
    max_severity   TEXT,                          -- worst data problem found
    batch_name     TEXT,
    arrived_at     TIMESTAMPTZ,                   -- when the file landed in MinIO
    dag_run_id     TEXT,
    processed_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Watermarks kept in the database (the ingest watermark is in MinIO)
CREATE TABLE IF NOT EXISTS analytics.etl_watermark (
    name        TEXT PRIMARY KEY,
    value       TIMESTAMPTZ,
    details     JSONB       NOT NULL DEFAULT '{}'::jsonb,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Every data problem found by common/checks.py
CREATE TABLE IF NOT EXISTS analytics.data_anomalies (
    id           BIGSERIAL PRIMARY KEY,
    detected_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    source       TEXT        NOT NULL,
    file_key     TEXT,
    batch_name   TEXT,
    check_name   TEXT        NOT NULL,
    severity     TEXT        NOT NULL CHECK (severity IN ('info', 'warning', 'critical')),
    message      TEXT        NOT NULL,
    action       TEXT,                            -- 'loaded' or 'quarantined'
    dag_run_id   TEXT
);
CREATE INDEX IF NOT EXISTS ix_anomalies_detected ON analytics.data_anomalies (detected_at DESC);

-- Health-check history (platform_health DAG)
CREATE TABLE IF NOT EXISTS analytics.platform_health (
    id          BIGSERIAL PRIMARY KEY,
    checked_at  TIMESTAMPTZ NOT NULL,
    check_name  TEXT        NOT NULL,
    status      TEXT        NOT NULL CHECK (status IN ('ok', 'warning', 'critical')),
    value       DOUBLE PRECISION,
    message     TEXT,
    details     JSONB       NOT NULL DEFAULT '{}'::jsonb
);
CREATE INDEX IF NOT EXISTS ix_health_checked ON analytics.platform_health (checked_at DESC, check_name);

-- Daily totals, kept up to date incrementally (only changed days are recalculated)
CREATE TABLE IF NOT EXISTS analytics.agg_daily_sales (
    order_date             DATE PRIMARY KEY,
    orders                 BIGINT         NOT NULL,
    revenue                NUMERIC(16, 2) NOT NULL,
    units                  BIGINT         NOT NULL,
    customers              BIGINT         NOT NULL,
    cancelled_or_refunded  BIGINT         NOT NULL,
    late_orders            BIGINT         NOT NULL,
    updated_at             TIMESTAMPTZ    NOT NULL DEFAULT now()
);

-- Views for the dashboards (revenue counts only Completed orders)
CREATE OR REPLACE VIEW analytics.v_daily_sales AS
SELECT order_date, orders, revenue, units, customers, cancelled_or_refunded, late_orders
FROM analytics.agg_daily_sales;

CREATE OR REPLACE VIEW analytics.v_kpis AS
SELECT
    COALESCE(SUM(net_amount) FILTER (WHERE status = 'Completed'), 0)            AS total_revenue,
    COUNT(*) FILTER (WHERE status = 'Completed')                                AS completed_orders,
    COUNT(DISTINCT customer_id)                                                 AS unique_customers,
    ROUND(COALESCE(AVG(net_amount) FILTER (WHERE status = 'Completed'), 0), 2)  AS avg_order_value,
    ROUND(100.0 * COUNT(*) FILTER (WHERE status IN ('Cancelled', 'Refunded'))
          / NULLIF(COUNT(*), 0), 2)                                             AS cancel_refund_rate_pct
FROM analytics.fact_sales;

CREATE OR REPLACE VIEW analytics.v_sales_by_category AS
SELECT category, SUM(net_amount) AS revenue, SUM(quantity) AS units, COUNT(*) AS orders
FROM analytics.fact_sales WHERE status = 'Completed' GROUP BY category;

CREATE OR REPLACE VIEW analytics.v_sales_by_country AS
SELECT country, SUM(net_amount) AS revenue, COUNT(*) AS orders, COUNT(DISTINCT customer_id) AS customers
FROM analytics.fact_sales WHERE status = 'Completed' GROUP BY country;

CREATE OR REPLACE VIEW analytics.v_sales_by_channel AS
SELECT channel, SUM(net_amount) AS revenue, COUNT(*) AS orders
FROM analytics.fact_sales WHERE status = 'Completed' GROUP BY channel;

CREATE OR REPLACE VIEW analytics.v_platform_health_latest AS
SELECT DISTINCT ON (check_name) check_name, status, value, message, checked_at
FROM analytics.platform_health
ORDER BY check_name, checked_at DESC;

CREATE OR REPLACE VIEW analytics.v_pipeline_freshness AS
SELECT
    MAX(processed_at) FILTER (WHERE status = 'loaded')                              AS last_load_at,
    EXTRACT(EPOCH FROM now() - MAX(processed_at) FILTER (WHERE status = 'loaded')) / 60
                                                                                    AS minutes_since_last_load,
    (SELECT value FROM analytics.etl_watermark WHERE name = 'sales_event_time')     AS event_time_watermark,
    (SELECT value FROM analytics.etl_watermark WHERE name = 'agg_daily_sales')      AS daily_totals_watermark
FROM analytics.etl_file_log;
