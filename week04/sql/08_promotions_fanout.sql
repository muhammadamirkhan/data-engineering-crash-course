-- Task 4: promotions, fan-out, and two fixes.
-- One order can carry several promotions, so order -> promotion is one-to-many.
-- Joining order-grain revenue to it repeats each order once per promotion.

SET client_min_messages = warning;   -- hide 'does not exist, skipping' notices

-- dim_promotion and a bridge table at order-promotion grain.
DROP TABLE IF EXISTS dw.bridge_order_promotion;
DROP TABLE IF EXISTS dw.dim_promotion;

CREATE TABLE dw.dim_promotion (
    promotion_key   int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    promotion_id    int  NOT NULL UNIQUE,
    promotion_code  text NOT NULL,
    promotion_name  text NOT NULL
);
INSERT INTO dw.dim_promotion (promotion_id, promotion_code, promotion_name)
SELECT promotion_id, promotion_code, promotion_name FROM src.promotions;

-- Grain: one row per promotion applied to an order.
-- allocation_weight splits each order across its promotions (1/n), so the
-- weights of one order always add up to 1.
CREATE TABLE dw.bridge_order_promotion (
    order_id           int NOT NULL,
    promotion_key      int NOT NULL REFERENCES dw.dim_promotion (promotion_key),
    allocation_weight  numeric NOT NULL,      -- unrounded, so 1/3 + 1/3 + 1/3 adds back to 1
    PRIMARY KEY (order_id, promotion_key)
);
INSERT INTO dw.bridge_order_promotion
SELECT
    op.order_id,
    p.promotion_key,
    1.0 / count(*) OVER (PARTITION BY op.order_id)
FROM src.order_promotions op
JOIN dw.dim_promotion p ON p.promotion_id = op.promotion_id;

\echo '--- 4a: the correct total, at order grain'
SELECT count(*) AS orders, sum(order_total) AS true_revenue
FROM dw.fact_order;

\echo '--- 4b: WRONG. Join orders straight to promotions, then SUM'
SELECT
    count(*)                  AS joined_rows,
    count(DISTINCT f.order_id) AS distinct_orders,
    sum(f.order_total)        AS inflated_revenue
FROM dw.fact_order f
LEFT JOIN dw.bridge_order_promotion b ON b.order_id = f.order_id;

\echo '--- 4c: the orders that got duplicated'
SELECT f.order_id, f.order_total, count(*) AS times_counted
FROM dw.fact_order f
JOIN dw.bridge_order_promotion b ON b.order_id = f.order_id
GROUP BY f.order_id, f.order_total
HAVING count(*) > 1
ORDER BY times_counted DESC, f.order_id
LIMIT 5;

\echo '--- 4d: FIX 1. Aggregate promotions to order grain first, then join'
WITH promos_per_order AS (
    SELECT
        b.order_id,
        count(*)                                           AS promotion_count,
        string_agg(p.promotion_code, ', ' ORDER BY p.promotion_code) AS promotion_codes
    FROM dw.bridge_order_promotion b
    JOIN dw.dim_promotion p ON p.promotion_key = b.promotion_key
    GROUP BY b.order_id                       -- now one row per order
),
orders_with_promos AS (
    SELECT
        f.order_id,
        f.order_total,
        COALESCE(ppo.promotion_count, 0) AS promotion_count,
        ppo.promotion_codes
    FROM dw.fact_order f
    LEFT JOIN promos_per_order ppo ON ppo.order_id = f.order_id
)
SELECT
    count(*)                   AS joined_rows,
    count(DISTINCT order_id)   AS distinct_orders,
    CASE WHEN count(*) = count(DISTINCT order_id) THEN 'PASS' ELSE 'FAIL' END AS order_key_unique,
    sum(order_total)           AS revenue,
    sum(order_total) FILTER (WHERE promotion_count > 0) AS revenue_with_any_promotion
FROM orders_with_promos;

\echo '--- 4e: FIX 2. Revenue by promotion through the bridge, using the allocation weight'
SELECT
    p.promotion_code,
    count(*)                                        AS orders_using_it,
    sum(f.order_total)                              AS revenue_of_orders_using_it,  -- not additive
    round(sum(f.order_total * b.allocation_weight), 2) AS allocated_revenue          -- additive
FROM dw.bridge_order_promotion b
JOIN dw.fact_order f     ON f.order_id = b.order_id
JOIN dw.dim_promotion p  ON p.promotion_key = b.promotion_key
GROUP BY p.promotion_code
ORDER BY p.promotion_code;

\echo '--- 4f: allocated revenue adds back up to the revenue of promoted orders'
SELECT
    round(sum(f.order_total * b.allocation_weight), 2)          AS total_allocated,
    (SELECT sum(order_total) FROM dw.fact_order
     WHERE order_id IN (SELECT order_id FROM dw.bridge_order_promotion)) AS revenue_with_any_promotion
FROM dw.bridge_order_promotion b
JOIN dw.fact_order f ON f.order_id = b.order_id;
