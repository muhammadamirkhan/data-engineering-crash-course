# Week 02: Advanced SQL

Window functions, deduplication, query plans and indexes, and running totals, all in PostgreSQL on top of the Week 1 setup.

> **AI assistance:** this week's queries, tests and README were built with help from Claude (Anthropic's AI assistant), including Task 1. The Task 3 explanation and the reflection were also drafted with Claude.

## What was done

| Task | File | What it does |
|---|---|---|
| Setup | `sql/00_setup_orders.sql` | Creates `orders` (2,000 clean orders, 200 customers) and `raw_orders` (500 orders arriving 1 to 4 times each, plus about 5% exact re-deliveries). Fixed seed, so every run gives the same data. |
| 1 | `sql/task1_first_latest_order.sql` | First and latest order date and order ID per customer, in one query with `FIRST_VALUE` over two windows. |
| 2 | `sql/task2_latest_version_per_order.sql` | Keeps only the latest version of each `order_id` in `raw_orders` with `ROW_NUMBER`. |
| 3 | `sql/task3_explain_index.sql`, `plans/` | `EXPLAIN ANALYZE` on a `PULocationID` filter before and after adding an index. |
| 4 | `sql/task4_running_7day_trips.sql` | Trips per day in January 2021 with a running 7-day total. |
| Tests | `tests/test_week02_sql.py` | 9 tests that check each answer against a simpler, independent calculation. |

Tasks 3 and 4 use the Week 1 taxi data (`yellow_taxi_trips`, 1,369,765 rows, and `zones`).

## How to run

Prerequisite: the Week 1 Postgres is running and the taxi data is loaded (see `week01/README.md`).

```bash
# 1. Start Postgres from Week 1
cd week01
docker compose up -d
cd ../week02

# 2. Shortcut for running a .sql file inside the Postgres container
run_sql() { docker compose -f ../week01/docker-compose.yml exec -T pgdatabase psql -U root -d ny_taxi < "$1"; }

# 3. Create the order tables, then run each task
run_sql sql/00_setup_orders.sql
run_sql sql/task1_first_latest_order.sql
run_sql sql/task2_latest_version_per_order.sql
run_sql sql/task3_explain_index.sql
run_sql sql/task4_running_7day_trips.sql

# 4. Tests (run after step 3)
uv sync
uv run pytest -q
```

Connection settings for the tests default to the Week 1 values (`root` / `root`, `localhost:5432`, `ny_taxi`) and can be changed with `PGHOST`, `PGPORT`, `PGUSER`, `PGPASSWORD` and `PGDATABASE`.

## Results

### Task 1: first and latest order per customer
200 rows, one per customer. First rows:

| customer_id | first_order_date | first_order_id | latest_order_date | latest_order_id |
|---|---|---|---|---|
| 1 | 2025-02-12 | 76 | 2025-11-15 | 1744 |
| 2 | 2025-01-22 | 777 | 2025-10-06 | 584 |
| 3 | 2025-01-04 | 1893 | 2025-11-30 | 1992 |

`order_id` breaks ties when a customer has two orders on the same date, so the result is the same on every run.

### Task 2: latest version of each order
`raw_orders` has 1,266 rows for 500 distinct orders. The query returns 500 rows, each with the maximum `updated_at` for its order. `raw_id` breaks ties for exact re-deliveries, so exactly one copy is kept.

### Task 3: plans before and after the index
Full plans: `plans/task3_before_index.txt` and `plans/task3_after_index.txt`.

| Filter | Rows returned | Before (plan node, time) | After (plan node, time) |
|---|---|---|---|
| `PULocationID = 138` (LaGuardia) | 16,907 | Parallel Seq Scan, ~59 ms | Bitmap Index Scan + Bitmap Heap Scan, ~12 ms |
| `PULocationID = 1` (Newark) | 53 | Parallel Seq Scan, ~53 ms | Bitmap Index Scan + Bitmap Heap Scan, ~0.1 ms |

**The node that changed:** `Parallel Seq Scan` (under `Gather`) became `Bitmap Index Scan` feeding a `Bitmap Heap Scan`.

**Explanation:** without an index, Postgres has no way of knowing where the matching rows are, so it reads the whole table (in parallel with 2 workers) and throws away every row that doesn't match. That's the "Rows Removed by Filter: 450,953" line, per worker. With the index, it first looks up the matching row locations in the index (Bitmap Index Scan), then reads only the table blocks that hold those rows (Bitmap Heap Scan). The "Rows Removed by Filter" line disappears.

The gain depends on how many rows match. Newark's 53 rows sit in 45 blocks, so the query went from ~53 ms to ~0.1 ms. LaGuardia's 16,907 rows are spread over 10,420 blocks, because the table is stored in pickup-time order and not by location. Postgres still has to visit a large part of the table, so the gain is smaller. For a filter that matches a large share of the table, the planner would ignore the index and keep the Seq Scan, because reading everything in order is cheaper than jumping around.

Timings vary by machine and by whether the data is already cached; the change in plan nodes is the result that matters.

### Task 4: running 7-day total of trips
31 rows, one per day of January 2021. Days 1 to 6 have fewer than 7 days in the window, shown in `days_in_window`. The first full window (7 January) is lower at 276,739 because it includes the quiet New Year days. From 8 January onwards the 7-day total stays between about 302,000 and 332,000 trips.

| trip_day | trips | running_7day_trips | days_in_window |
|---|---|---|---|
| 2021-01-01 | 24,827 | 24,827 | 1 |
| 2021-01-07 | 50,290 | 276,739 | 7 |
| 2021-01-31 | 31,183 | 329,358 | 7 |

The sum of `trips` over the month equals the January total for the half-open date filter (checked in the tests).

## What broke (and the fixes)

- **`LAST_VALUE` returns the wrong row.** With an `ORDER BY` in the window, the default frame ends at the current row, so `LAST_VALUE` gives the current row instead of the latest order. Fix: `FIRST_VALUE` over a descending window, as in Task 1.
- **Duplicate re-deliveries.** Some rows in `raw_orders` share both `order_id` and `updated_at`. `RANK` would keep both copies, so `ROW_NUMBER` with `raw_id` as a tie-breaker is used.
- **`ROWS BETWEEN 6 PRECEDING` counts rows, not days.** If a day had no trips, the window would quietly stretch over 8 or more days. Fix: a `generate_series` calendar with a `LEFT JOIN`, so every day exists (0 trips if empty).
- **Dirty dates.** The January file contains pickups outside January 2021. A half-open filter (`>= '2021-01-01' AND < '2021-02-01'`) keeps all of 31 January and drops the rest. `BETWEEN '2021-01-01' AND '2021-01-31'` would miss almost all of the 31st, since the column is a timestamp.
- **A small index gain for LaGuardia was surprising.** It's explained in Task 3: the matching rows are spread across most of the table's blocks.

## Reflection

- **Hard:** I fell behind schedule and used Claude to build this week's tasks, so I'm learning window functions and query plans by working back through finished code rather than writing them from scratch.
- **Hard:** I didn't expect the LaGuardia filter to speed up so little after adding the index. It only made sense once I saw how many table blocks the matching rows were spread across.
- **Differently:** finish the DataLemur lessons and the lab first, then write Task 1 myself before looking at any solution.
- **Differently:** test each query on its edge cases (ties, days with no data, timestamp ranges) before trusting the output.
- **Question for the mentor:** in production, how do you decide whether a column is worth indexing, given the extra storage and slower inserts?
