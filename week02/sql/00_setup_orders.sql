-- Week 2 setup: creates the two order tables used by Task 1 and Task 2.
-- The taxi data from Week 1 (yellow_taxi_trips, zones) is used by Task 3 and Task 4.
-- Data is generated with a fixed seed, so every run produces the same rows.

SELECT setseed(0.42);

-- orders: one row per order (clean). Used by Task 1.
DROP TABLE IF EXISTS orders;
CREATE TABLE orders AS
SELECT
    g                                                        AS order_id,
    1 + floor(random() * 200)::int                           AS customer_id,
    DATE '2025-01-01' + floor(random() * 365)::int           AS order_date,
    round((10 + random() * 490)::numeric, 2)                 AS amount
FROM generate_series(1, 2000) AS g;

-- raw_orders: what an ingestion feed really delivers.
-- The same order_id arrives several times as its status changes,
-- each version with a later updated_at. A few rows are exact
-- re-deliveries of the same version (same order_id and updated_at).
DROP TABLE IF EXISTS raw_orders;
CREATE TABLE raw_orders AS
WITH base AS (
    SELECT
        g                                                    AS order_id,
        1 + floor(random() * 200)::int                       AS customer_id,
        TIMESTAMP '2025-06-01' + random() * INTERVAL '180 days' AS created_at,
        1 + floor(random() * 4)::int                         AS n_versions
    FROM generate_series(1, 500) AS g
),
versions AS (
    SELECT
        b.order_id,
        b.customer_id,
        v                                                    AS version_no,
        (ARRAY['created', 'paid', 'shipped', 'delivered'])[v] AS status,
        b.created_at + (v - 1) * INTERVAL '1 day'
                     + random() * INTERVAL '6 hours'         AS updated_at
    FROM base b
    CROSS JOIN LATERAL generate_series(1, b.n_versions) AS v
)
SELECT order_id, customer_id, status, updated_at
FROM versions
UNION ALL
-- exact duplicates of about 5% of rows (re-delivered messages)
SELECT order_id, customer_id, status, updated_at
FROM versions
WHERE random() < 0.05;

-- surrogate key so every physical row can be told apart
ALTER TABLE raw_orders ADD COLUMN raw_id bigint GENERATED ALWAYS AS IDENTITY;

SELECT 'orders' AS table_name, count(*) AS row_count FROM orders
UNION ALL
SELECT 'raw_orders', count(*) FROM raw_orders;
