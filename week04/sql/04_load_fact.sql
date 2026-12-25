-- Week 4, step 4: load fact_order_line. Safe to re-run: existing lines are skipped.
--
-- The customer is looked up "as of" the order date: the dimension version
-- whose [valid_from, valid_to) range contains order_date. That's what makes an
-- order placed before a customer moved keep reporting under the old region.
-- LEFT JOIN + COALESCE(..., -1): a missing dimension row gives the unknown
-- member instead of silently dropping the line.

INSERT INTO dw.fact_order_line (
    order_id, line_number, date_key, customer_key, product_key, order_status,
    quantity, unit_price, discount_amount, line_amount
)
SELECT
    i.order_id,
    i.line_number,
    COALESCE(dd.date_key, -1),
    COALESCE(dc.customer_key, -1),
    COALESCE(dp.product_key, -1),
    o.status,
    i.quantity,
    i.unit_price,
    i.discount_amount,
    i.quantity * i.unit_price - i.discount_amount
FROM src.order_items i
JOIN src.orders o ON o.order_id = i.order_id
LEFT JOIN dw.dim_date dd     ON dd.full_date = o.order_date
LEFT JOIN dw.dim_product dp  ON dp.product_id = i.product_id
LEFT JOIN dw.dim_customer dc ON dc.customer_id = o.customer_id
                            AND o.order_date >= dc.valid_from
                            AND o.order_date <  dc.valid_to
ON CONFLICT (order_id, line_number) DO NOTHING;

SELECT count(*) AS fact_rows FROM dw.fact_order_line;
