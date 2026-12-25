-- Task 3 proofs.

\echo '--- Task 3a: both versions of customer 7, exactly one current'
SELECT customer_key, customer_id, region, valid_from, valid_to, is_current
FROM dw.dim_customer
WHERE customer_id = 7
ORDER BY valid_from;

\echo '--- Task 3b: every customer has exactly one current version (must return 0 rows)'
SELECT customer_id, count(*) FILTER (WHERE is_current) AS current_versions
FROM dw.dim_customer
WHERE customer_key > 0
GROUP BY customer_id
HAVING count(*) FILTER (WHERE is_current) <> 1;

\echo '--- Task 3c: no overlapping versions for the same customer (must return 0 rows)'
SELECT a.customer_id, a.customer_key, b.customer_key
FROM dw.dim_customer a
JOIN dw.dim_customer b
  ON a.customer_id = b.customer_id
 AND a.customer_key < b.customer_key
 AND a.valid_from < b.valid_to
 AND b.valid_from < a.valid_to;

\echo '--- Task 3d (P5): orders before the move report under the old region'
SELECT
    c.region,
    c.is_current            AS current_version,
    min(d.full_date)        AS first_order,
    max(d.full_date)        AS last_order,
    count(DISTINCT f.order_id) AS orders,
    sum(f.line_amount)      AS revenue
FROM dw.fact_order_line f
JOIN dw.dim_customer c ON c.customer_key = f.customer_key
JOIN dw.dim_date d     ON d.date_key = f.date_key
WHERE c.customer_id = 7
GROUP BY c.region, c.is_current
ORDER BY first_order;
