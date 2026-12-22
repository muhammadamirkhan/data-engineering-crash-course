-- Task 2: raw_orders receives the same order_id several times with different
-- updated_at. Keep only the latest version of each order.
--
-- ROW_NUMBER numbers the versions of each order from newest (1) to oldest.
-- raw_id is the tie-breaker: when the same version was delivered twice
-- (same updated_at), ROW_NUMBER still picks exactly one of them.
-- RANK or DENSE_RANK would return both copies on a tie, which is why
-- ROW_NUMBER is the right function for deduplication.

WITH ranked AS (
    SELECT
        order_id,
        customer_id,
        status,
        updated_at,
        ROW_NUMBER() OVER (
            PARTITION BY order_id
            ORDER BY updated_at DESC, raw_id DESC
        ) AS rn
    FROM raw_orders
)
SELECT order_id, customer_id, status, updated_at
FROM ranked
WHERE rn = 1
ORDER BY order_id;
