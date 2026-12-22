-- Task 1: for every customer, the first and latest order date and order ID,
-- in one query, using window functions.
--
-- Two windows over the same partition (customer_id):
--   w_first  sorts oldest first  -> FIRST_VALUE gives the first order
--   w_latest sorts newest first  -> FIRST_VALUE gives the latest order
-- order_id is a tie-breaker when a customer has two orders on the same date,
-- so the result is deterministic.
--
-- FIRST_VALUE on a descending window is used instead of LAST_VALUE on purpose:
-- LAST_VALUE with the default frame (RANGE BETWEEN UNBOUNDED PRECEDING AND
-- CURRENT ROW) returns the current row, not the last row of the partition.
--
-- Window functions keep one row per order, so DISTINCT collapses the result
-- to one row per customer.

SELECT DISTINCT
    customer_id,
    FIRST_VALUE(order_date) OVER w_first  AS first_order_date,
    FIRST_VALUE(order_id)   OVER w_first  AS first_order_id,
    FIRST_VALUE(order_date) OVER w_latest AS latest_order_date,
    FIRST_VALUE(order_id)   OVER w_latest AS latest_order_id
FROM orders
WINDOW
    w_first  AS (PARTITION BY customer_id ORDER BY order_date ASC,  order_id ASC),
    w_latest AS (PARTITION BY customer_id ORDER BY order_date DESC, order_id DESC)
ORDER BY customer_id;
