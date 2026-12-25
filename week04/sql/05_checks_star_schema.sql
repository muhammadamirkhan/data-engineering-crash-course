-- Task 2 proofs. Each check prints a pass/fail line; a FAIL means the model is broken.

\echo '--- Task 2a: fact primary key is unique'
-- The table has a UNIQUE (order_id, line_number) constraint, so a duplicate
-- couldn't be inserted. This query proves it from the data side too.
SELECT
    count(*)                                         AS fact_rows,
    count(DISTINCT order_line_key)                   AS distinct_surrogate_keys,
    count(DISTINCT (order_id, line_number))          AS distinct_natural_keys,
    CASE WHEN count(*) = count(DISTINCT (order_id, line_number))
         THEN 'PASS' ELSE 'FAIL' END                 AS result
FROM dw.fact_order_line;

\echo '--- Task 2b: orphaned foreign keys (must return 0 rows)'
-- A fact row is an orphan if its key matches no dimension row.
SELECT 'date' AS dimension, f.order_line_key, f.date_key AS orphan_key
FROM dw.fact_order_line f
LEFT JOIN dw.dim_date d ON d.date_key = f.date_key
WHERE d.date_key IS NULL
UNION ALL
SELECT 'product', f.order_line_key, f.product_key
FROM dw.fact_order_line f
LEFT JOIN dw.dim_product p ON p.product_key = f.product_key
WHERE p.product_key IS NULL
UNION ALL
SELECT 'customer', f.order_line_key, f.customer_key
FROM dw.fact_order_line f
LEFT JOIN dw.dim_customer c ON c.customer_key = f.customer_key
WHERE c.customer_key IS NULL;

\echo '--- Task 2c: rows that fell back to the unknown member (should be 0)'
SELECT count(*) AS unknown_member_rows
FROM dw.fact_order_line
WHERE date_key = -1 OR product_key = -1 OR customer_key = -1;

\echo '--- Task 2d: reconciliation with the source'
SELECT
    (SELECT count(*) FROM src.order_items)               AS source_lines,
    (SELECT count(*) FROM dw.fact_order_line)            AS fact_lines,
    (SELECT sum(order_total) FROM src.orders)            AS source_revenue,
    (SELECT sum(line_amount) FROM dw.fact_order_line)    AS fact_revenue;
