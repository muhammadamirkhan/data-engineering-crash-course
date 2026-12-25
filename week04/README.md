# Week 04: Data Modeling

An e-commerce star schema in Postgres: an order-line fact with date, product and customer dimensions, an SCD Type 2 customer dimension, and a promotions bridge that shows (and fixes) join fan-out.

> **AI assistance:** this week's SQL, tests, ERD and README were built with help from Claude (Anthropic's AI assistant), including the Task 4 explanation and the reflection.

## What was done

| Step | File | What it does |
|---|---|---|
| Source data | `sql/01_source_data.sql` | Creates the e-commerce source (schema `src`): 50 customers, 30 products, 400 orders, 978 order lines, 5 promotions, 409 order-promotion links. Fixed seed, so every run gives the same data. |
| Star schema | `sql/02_star_schema.sql` | Creates schema `dw`: `dim_date`, `dim_product`, `dim_customer` (SCD2), `fact_order_line`, and the `fact_order` view. |
| Loads | `sql/03_load_dimensions.sql`, `sql/04_load_fact.sql` | Idempotent loads. A rerun with no source change adds 0 rows. |
| Task 2 | `sql/05_checks_star_schema.sql` | Unique fact key, zero orphaned foreign keys, reconciliation with the source. |
| Task 3 | `sql/06_scd2_customer_moves.sql`, `sql/07_checks_scd2.sql` | Customer 7 moves region, versions are checked, and the old orders keep the old region. |
| Task 4 | `sql/08_promotions_fanout.sql` | Promotions bridge, the inflated SUM, and two fixes. |
| ERD | `erd.md` | Mermaid diagram of the star schema (GitHub renders it). |
| Runner | `run_all.sh` | Runs every step in order and prints all the proofs. |
| Tests | `tests/test_week04_model.py` | 13 tests that check every pass criterion against the database. |

**About the data:** the assignment refers to an e-commerce dataset without naming one, so `01_source_data.sql` generates a small, realistic one. That keeps the whole week runnable from a clean checkout with no downloads.

## How to run

Prerequisite: the Week 1 Postgres (`week01/docker-compose.yml`).

```bash
# 1. Start Postgres from Week 1
cd week01
docker compose up -d
cd ../week04

# 2. Build everything and print the proofs (safe to run again: it resets and rebuilds)
bash run_all.sh

# 3. Tests
uv sync
uv run pytest -q
```

`run_all.sh` runs the `.sql` files through `docker compose exec` into the Week 1 container. To use another connection, set `PSQL`, for example `PSQL="psql -h localhost -U root -d ny_taxi -v ON_ERROR_STOP=1 -q" bash run_all.sh`. The tests read `PGHOST`, `PGPORT`, `PGUSER`, `PGPASSWORD` and `PGDATABASE`, which default to the Week 1 values.

## Task 1: grain statements and ERD

ERD: [`erd.md`](erd.md).

| Fact | Grain statement | Surrogate key | Natural key | Joins to |
|---|---|---|---|---|
| `fact_order_line` | One row per product line on a customer order, dated by the order date. | `order_line_key` | `(order_id, line_number)` | `dim_date` (date_key), `dim_customer` (customer_key: the version valid on the order date), `dim_product` (product_key). `order_id` and `order_status` are degenerate dimensions. |
| `fact_order` (view) | One row per customer order. | None of its own: it's a view that rolls `fact_order_line` up, so it can never disagree with the lines. | `order_id` | `dim_date`, `dim_customer`, and `bridge_order_promotion` (order_id) |
| `bridge_order_promotion` | One row per promotion applied to an order. | None: the composite key `(order_id, promotion_key)` identifies a row. | `(order_id, promotion_id)` | `fact_order` (order_id), `dim_promotion` (promotion_key) |

Dimensions: `dim_date` (key `yyyymmdd`), `dim_product` (SCD Type 1), `dim_customer` (SCD Type 2), `dim_promotion`. Each has an "unknown" member with key `-1`.

## Task 2: star schema checks

From `run_all.sh`:
```
--- Task 2a: fact primary key is unique
 fact_rows | distinct_surrogate_keys | distinct_natural_keys | result
       978 |                     978 |                   978 | PASS

--- Task 2b: orphaned foreign keys (must return 0 rows)
(0 rows)

--- Task 2d: reconciliation with the source
 source_lines | fact_lines | source_revenue | fact_revenue
          978 |        978 |      283484.78 |    283484.78
```

The table also has `UNIQUE (order_id, line_number)` and real foreign keys, so the database itself refuses duplicates and orphans. The orphan query proves the loaded data is clean. The fact load uses `LEFT JOIN` + `COALESCE(key, -1)` instead of inner joins, so a line with a missing dimension would show up under "unknown" rather than vanish from the totals.

## Task 3: SCD Type 2 customer dimension

How the load works (`03_load_dimensions.sql`):
1. If a customer's `region` or `customer_name` changed, close the current version: `valid_to` = the change date and `is_current` = false.
2. Insert a new current version for every customer that has none (new customers and the ones just closed). The new version starts on the change date and runs to `9999-12-31`.
3. Versions are half-open: `[valid_from, valid_to)`. The fact load picks the version whose range contains the order date.

A partial unique index (`customer_id WHERE is_current`) makes two current versions for one customer impossible.

Customer 7 moves from Central to West on 2026-06-01, then orders on 2026-06-15:
```
--- Task 3a: both versions of customer 7, exactly one current
 customer_key | customer_id | region  | valid_from |  valid_to  | is_current
            7 |           7 | Central | 1900-01-01 | 2026-06-01 | f
           51 |           7 | West    | 2026-06-01 | 9999-12-31 | t
```

Rerunning both loads straight after adds nothing: customer versions stay at 51 and fact rows at 979.

**P5: an order placed before the move still reports under the old region**
```
--- Task 3d (P5)
 region  | current_version | first_order | last_order | orders | revenue
 Central | f               | 2026-01-21  | 2026-05-29 |     18 | 12564.96
 West    | t               | 2026-06-15  | 2026-06-15 |      1 |   278.74
```
All 18 orders before the move stay under Central. Only the new order counts for West. If the dimension simply overwrote the region (Type 1), Central's history would silently move to West.

## Task 4: promotions and fan-out

One order can carry 0 to 3 promotions. `bridge_order_promotion` has one row per order-promotion pair.

**Wrong:** joining orders straight to promotions and summing:
```
--- 4a: the correct total, at order grain
 orders | true_revenue
    401 |    283763.52

--- 4b: WRONG. Join orders straight to promotions, then SUM
 joined_rows | distinct_orders | inflated_revenue
         526 |             401 |        369078.17
```
526 rows for 401 orders: an order with 3 promotions is counted 3 times. Revenue is inflated by 85,314.65 (+30%).

**Fix 1: aggregate promotions to order grain first, then join**
```
--- 4d
 joined_rows | distinct_orders | order_key_unique |  revenue  | revenue_with_any_promotion
         401 |             401 | PASS             | 283763.52 |                  198416.69
```
The promotions are rolled up to one row per order (`count(*)`, `string_agg` of codes) before the join, so the order key stays unique and revenue is correct.

**Fix 2: bridge table with an allocation weight**
Each order's revenue is split across its promotions (`allocation_weight` = 1 / number of promotions). Revenue by promotion then adds up correctly:
```
--- 4e
 promotion_code | orders_using_it | revenue_of_orders_using_it | allocated_revenue
 BUNDLE         |              78 |                   54816.89 |          39285.50
 FREESHIP       |              98 |                   67700.96 |          48995.42
 LOYAL5         |              66 |                   44910.70 |          32181.22
 SPRING26       |              97 |                   69514.48 |          48791.08
 WELCOME10      |              70 |                   46788.31 |          29163.46

--- 4f: allocated revenue adds back up to the revenue of promoted orders
 total_allocated | revenue_with_any_promotion
       198416.69 |                  198416.69
```
"Revenue of orders using it" is a valid question ("how much did orders with FREESHIP bring in?"), but its column must never be summed across promotions. The allocated column can be summed.

**Why most wrong numbers are grain mistakes (P4):**
A SUM is only correct if every row it adds is a different instance of the thing being measured. Order totals live at order grain, so they must be summed over one row per order. Joining to anything finer, like promotions per order, quietly changes the grain to one row per order-promotion pair. Nothing errors and the query looks right, but every order with several promotions is counted several times. The same happens with returns per order, shipments per order or tags per customer. The opposite mistake is the same problem in reverse: an inner join to something that's missing for some rows drops them and undercounts. Most wrong dashboard numbers come from a join that changed the grain without anyone noticing. Hence the habits used here: write the grain down before writing SQL, bring every table to the same grain before joining, and check that the key is still unique after every join (`count(*) = count(DISTINCT key)`).

## What broke (and the fixes)

- **Allocated revenue was 2 cents off.** The first version stored `allocation_weight` as `numeric(9, 6)`, so three weights of 0.333333 added up to 0.999999, not 1. Fix: store the weight unrounded and round only the final result. Test `test_bridge_weights_add_up_to_one_per_order` guards it.
- **Inner joins in the fact load would hide bad data.** A line whose product or customer is missing from a dimension would disappear from revenue. Fix: `LEFT JOIN` + the `-1` unknown member, and a reconciliation check against the source.
- **The first customer version needs a start date that covers old orders.** If version 1 started on the load date, every historical order would find no matching version. Fix: the first version starts at `1900-01-01`, and later versions start on the change date.
- **Overlapping SCD2 ranges.** With inclusive `BETWEEN valid_from AND valid_to`, an order on the change date would match both versions and fan out. Fix: half-open ranges, `>= valid_from AND < valid_to`, plus a check that no two versions overlap.
- **Running the change twice.** A rerun must not close the new version and create a third. The load only closes versions whose tracked attributes differ from the source, so the second run finds nothing to change.

## Reflection

- **Hard:** I'm behind on the course and used Claude to build this week's model, so I'm learning dimensional modelling from the finished code rather than designing it myself.
- **Hard:** SCD Type 2 has many small rules (first version start date, half-open ranges, one current row), and getting any of them wrong breaks history quietly.
- **Differently:** I'd write the grain statement first and run a key-uniqueness check after every join from the start, not only in Task 4.
- **Differently:** I'd design and test against a real public e-commerce dataset (for example Olist), since generated data is cleaner than real data.
- **Question for the mentor:** when a dimension has a few attributes that change often, when should we split them into a separate mini-dimension instead of creating SCD2 versions?
