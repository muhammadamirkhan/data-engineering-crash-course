-- Task 3: customer 7 moves region on 2026-06-01, then places a new order.
-- Run order (run_all.sh does this):
--   06_scd2_customer_moves.sql -> 03_load_dimensions.sql -> 04_load_fact.sql
--   then 03 again to prove a rerun adds 0 rows, then 07_checks_scd2.sql

-- The change in the source system.
UPDATE src.customers
SET region = CASE WHEN region = 'West' THEN 'East' ELSE 'West' END,
    updated_at = DATE '2026-06-01'
WHERE customer_id = 7;

-- A new order placed after the move (2026-06-15).
INSERT INTO src.orders (order_id, customer_id, order_date, status, order_total)
VALUES (401, 7, DATE '2026-06-15', 'delivered', 0);
INSERT INTO src.order_items (order_id, line_number, product_id, quantity, unit_price, discount_amount)
SELECT 401, 1, product_id, 2, unit_price, 0 FROM src.products WHERE product_id = 1;
UPDATE src.orders SET order_total = (
    SELECT sum(quantity * unit_price - discount_amount) FROM src.order_items WHERE order_id = 401
) WHERE order_id = 401;

SELECT customer_id, region, updated_at FROM src.customers WHERE customer_id = 7;
