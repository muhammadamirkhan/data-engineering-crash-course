-- Week 4, step 3: load the product dimension (Type 1) and the customer
-- dimension (Type 2). Safe to re-run: a run with no source changes adds 0 rows.

-- dim_product, Type 1: insert new products, overwrite changed attributes.
INSERT INTO dw.dim_product (product_id, product_name, category, list_price)
SELECT product_id, product_name, category, unit_price
FROM src.products
ON CONFLICT (product_id) DO UPDATE
SET product_name = EXCLUDED.product_name,
    category     = EXCLUDED.category,
    list_price   = EXCLUDED.list_price
WHERE (dw.dim_product.product_name, dw.dim_product.category, dw.dim_product.list_price)
      IS DISTINCT FROM (EXCLUDED.product_name, EXCLUDED.category, EXCLUDED.list_price);

-- dim_customer, Type 2 on customer_name and region.
-- Step A: close the current version of every customer whose tracked attributes changed.
--         The old version ends on the date the change took effect (src.updated_at).
UPDATE dw.dim_customer d
SET valid_to   = s.updated_at,
    is_current = false
FROM src.customers s
WHERE d.customer_id = s.customer_id
  AND d.is_current
  AND (d.customer_name, d.region) IS DISTINCT FROM (s.customer_name, s.region);

-- Step B: add a current version for every customer that has none:
--         brand-new customers, and the ones closed in step A.
--         A customer's first version starts at 1900-01-01 so every historical
--         order finds a match; later versions start on the change date.
INSERT INTO dw.dim_customer (customer_id, customer_name, email, region, valid_from)
SELECT
    s.customer_id,
    s.customer_name,
    s.email,
    s.region,
    CASE
        WHEN EXISTS (SELECT 1 FROM dw.dim_customer old WHERE old.customer_id = s.customer_id)
        THEN s.updated_at
        ELSE DATE '1900-01-01'
    END
FROM src.customers s
WHERE NOT EXISTS (
    SELECT 1 FROM dw.dim_customer d
    WHERE d.customer_id = s.customer_id AND d.is_current
);

SELECT
    (SELECT count(*) FROM dw.dim_product  WHERE product_key  > 0) AS products,
    (SELECT count(*) FROM dw.dim_customer WHERE customer_key > 0) AS customer_versions,
    (SELECT count(*) FROM dw.dim_customer WHERE customer_key > 0 AND is_current) AS current_customers;
