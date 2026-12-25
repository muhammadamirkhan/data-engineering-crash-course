-- Week 4, step 1: the e-commerce source data (schema src).
-- Plays the role of the operational database the warehouse loads from.
-- Generated with a fixed seed, so every run produces the same rows.
-- Re-running this file resets the source to its original state.

SET client_min_messages = warning;   -- hide 'does not exist, skipping' notices

DROP SCHEMA IF EXISTS src CASCADE;
CREATE SCHEMA src;
SELECT setseed(0.4);

CREATE TABLE src.customers (
    customer_id    int PRIMARY KEY,
    customer_name  text NOT NULL,
    email          text NOT NULL,
    region         text NOT NULL,
    signup_date    date NOT NULL,
    updated_at     date NOT NULL          -- date of the last change to this row
);
INSERT INTO src.customers
SELECT
    g,
    'Customer ' || lpad(g::text, 3, '0'),
    'customer' || g || '@example.com',
    (ARRAY['North', 'South', 'East', 'West', 'Central'])[1 + floor(random() * 5)::int],
    DATE '2025-06-01' + floor(random() * 180)::int,
    DATE '2025-12-31'
FROM generate_series(1, 50) AS g;

CREATE TABLE src.products (
    product_id    int PRIMARY KEY,
    product_name  text NOT NULL,
    category      text NOT NULL,
    unit_price    numeric(10, 2) NOT NULL
);
INSERT INTO src.products
SELECT
    g,
    'Product ' || lpad(g::text, 3, '0'),
    (ARRAY['Electronics', 'Home', 'Fashion', 'Sports', 'Books'])[1 + (g % 5)],
    round((5 + random() * 295)::numeric, 2)
FROM generate_series(1, 30) AS g;

-- Order header: one row per order, order_total = sum of its lines.
CREATE TABLE src.orders (
    order_id     int PRIMARY KEY,
    customer_id  int NOT NULL REFERENCES src.customers,
    order_date   date NOT NULL,
    status       text NOT NULL,
    order_total  numeric(12, 2)
);
INSERT INTO src.orders (order_id, customer_id, order_date, status)
SELECT
    g,
    1 + floor(random() * 50)::int,
    DATE '2026-01-01' + floor(random() * 151)::int,      -- Jan to May 2026
    (ARRAY['delivered', 'delivered', 'delivered', 'shipped', 'cancelled'])[1 + floor(random() * 5)::int]
FROM generate_series(1, 400) AS g;

-- Order lines: 1 to 4 per order.
CREATE TABLE src.order_items (
    order_id         int NOT NULL REFERENCES src.orders,
    line_number      int NOT NULL,
    product_id       int NOT NULL REFERENCES src.products,
    quantity         int NOT NULL,
    unit_price       numeric(10, 2) NOT NULL,
    discount_amount  numeric(10, 2) NOT NULL,
    PRIMARY KEY (order_id, line_number)
);
INSERT INTO src.order_items
SELECT
    o.order_id,
    l,
    p.product_id,
    q.quantity,
    p.unit_price,
    round(p.unit_price * q.quantity * (CASE WHEN random() < 0.2 THEN 0.10 ELSE 0 END), 2)
FROM src.orders o
CROSS JOIN LATERAL generate_series(1, 1 + floor(random() * 4)::int + (o.order_id * 0)) AS l
CROSS JOIN LATERAL (SELECT 1 + floor(random() * 30)::int + (l * 0) AS pid) r
JOIN src.products p ON p.product_id = r.pid
CROSS JOIN LATERAL (SELECT 1 + floor(random() * 3)::int + (l * 0) AS quantity) q;

UPDATE src.orders o
SET order_total = t.total
FROM (
    SELECT order_id, sum(quantity * unit_price - discount_amount) AS total
    FROM src.order_items
    GROUP BY order_id
) t
WHERE t.order_id = o.order_id;

-- Promotions: one order can carry several promotions (used in Task 4).
CREATE TABLE src.promotions (
    promotion_id    int PRIMARY KEY,
    promotion_code  text NOT NULL,
    promotion_name  text NOT NULL
);
INSERT INTO src.promotions VALUES
    (1, 'WELCOME10', 'Welcome discount'),
    (2, 'FREESHIP',  'Free shipping'),
    (3, 'SPRING26',  'Spring sale'),
    (4, 'LOYAL5',    'Loyalty points'),
    (5, 'BUNDLE',    'Bundle offer');

CREATE TABLE src.order_promotions (
    order_id      int NOT NULL REFERENCES src.orders,
    promotion_id  int NOT NULL REFERENCES src.promotions,
    PRIMARY KEY (order_id, promotion_id)
);
-- About half the orders get 1 promotion, some get 2 or 3.
INSERT INTO src.order_promotions
SELECT DISTINCT o.order_id, 1 + floor(random() * 5)::int + (k * 0)
FROM src.orders o
CROSS JOIN LATERAL generate_series(1, (ARRAY[0, 0, 1, 1, 1, 2, 3])[1 + floor(random() * 7)::int + (o.order_id * 0)]) AS k;

SELECT 'customers' AS source_table, count(*) AS row_count FROM src.customers
UNION ALL SELECT 'products', count(*) FROM src.products
UNION ALL SELECT 'orders', count(*) FROM src.orders
UNION ALL SELECT 'order_items', count(*) FROM src.order_items
UNION ALL SELECT 'promotions', count(*) FROM src.promotions
UNION ALL SELECT 'order_promotions', count(*) FROM src.order_promotions;
