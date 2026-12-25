"""Checks every Week 4 pass criterion against the database.

Run ./run_all.sh first. Connection settings come from environment variables
and default to the Week 1 docker-compose values.
"""

import os
from datetime import date
from decimal import Decimal
from pathlib import Path

import psycopg
import pytest

SQL_DIR = Path(__file__).resolve().parents[1] / "sql"


@pytest.fixture(scope="module")
def conn():
    with psycopg.connect(
        host=os.getenv("PGHOST", "localhost"),
        port=os.getenv("PGPORT", "5432"),
        user=os.getenv("PGUSER", "root"),
        password=os.getenv("PGPASSWORD", "root"),
        dbname=os.getenv("PGDATABASE", "ny_taxi"),
        autocommit=True,
    ) as c:
        yield c


def one(conn, sql, *params):
    return conn.execute(sql, params).fetchone()


def rows(conn, sql, *params):
    return conn.execute(sql, params).fetchall()


# Task 2: star schema ----------------------------------------------------

def test_fact_natural_key_is_unique(conn):
    total, distinct = one(
        conn, "SELECT count(*), count(DISTINCT (order_id, line_number)) FROM dw.fact_order_line"
    )
    assert total == distinct > 0


def test_no_orphaned_foreign_keys(conn):
    orphans = one(conn, """
        SELECT count(*) FROM dw.fact_order_line f
        LEFT JOIN dw.dim_date d     ON d.date_key = f.date_key
        LEFT JOIN dw.dim_product p  ON p.product_key = f.product_key
        LEFT JOIN dw.dim_customer c ON c.customer_key = f.customer_key
        WHERE d.date_key IS NULL OR p.product_key IS NULL OR c.customer_key IS NULL
    """)[0]
    assert orphans == 0


def test_no_rows_fell_back_to_unknown_member(conn):
    assert one(conn, """
        SELECT count(*) FROM dw.fact_order_line
        WHERE date_key = -1 OR product_key = -1 OR customer_key = -1
    """)[0] == 0


def test_fact_reconciles_with_source(conn):
    src_lines, src_revenue = one(conn, "SELECT count(*), sum(quantity * unit_price - discount_amount) FROM src.order_items")
    fact_lines, fact_revenue = one(conn, "SELECT count(*), sum(line_amount) FROM dw.fact_order_line")
    assert (src_lines, src_revenue) == (fact_lines, fact_revenue)


# Task 3: SCD Type 2 -----------------------------------------------------

def test_customer_7_has_two_versions_one_current(conn):
    versions = rows(conn, """
        SELECT region, valid_from, valid_to, is_current
        FROM dw.dim_customer WHERE customer_id = 7 ORDER BY valid_from
    """)
    assert len(versions) == 2
    (old_region, _, old_to, old_current), (new_region, new_from, new_to, new_current) = versions
    assert old_region != new_region
    assert (old_current, new_current) == (False, True)
    assert old_to == new_from == date(2026, 6, 1)
    assert new_to == date(9999, 12, 31)


def test_every_customer_has_exactly_one_current_version(conn):
    assert rows(conn, """
        SELECT customer_id FROM dw.dim_customer
        GROUP BY customer_id
        HAVING count(*) FILTER (WHERE is_current) <> 1
    """) == []


def test_versions_never_overlap(conn):
    assert one(conn, """
        SELECT count(*) FROM dw.dim_customer a
        JOIN dw.dim_customer b
          ON a.customer_id = b.customer_id AND a.customer_key < b.customer_key
         AND a.valid_from < b.valid_to AND b.valid_from < a.valid_to
    """)[0] == 0


def test_rerunning_the_loads_adds_zero_rows(conn):
    before = one(conn, "SELECT (SELECT count(*) FROM dw.dim_customer), (SELECT count(*) FROM dw.fact_order_line)")
    conn.execute((SQL_DIR / "03_load_dimensions.sql").read_text())
    conn.execute((SQL_DIR / "04_load_fact.sql").read_text())
    after = one(conn, "SELECT (SELECT count(*) FROM dw.dim_customer), (SELECT count(*) FROM dw.fact_order_line)")
    assert before == after


def test_p5_orders_before_the_move_keep_the_old_region(conn):
    by_period = dict(rows(conn, """
        SELECT d.full_date < DATE '2026-06-01' AS before_move,
               array_agg(DISTINCT c.region)
        FROM dw.fact_order_line f
        JOIN dw.dim_customer c ON c.customer_key = f.customer_key
        JOIN dw.dim_date d     ON d.date_key = f.date_key
        WHERE c.customer_id = 7
        GROUP BY 1
    """))
    old_region, new_region = one(conn, """
        SELECT
            max(region) FILTER (WHERE NOT is_current),
            max(region) FILTER (WHERE is_current)
        FROM dw.dim_customer WHERE customer_id = 7
    """)
    assert by_period[True] == [old_region]
    assert by_period[False] == [new_region]


# Task 4: fan-out --------------------------------------------------------

def test_direct_join_inflates_revenue(conn):
    true_revenue = one(conn, "SELECT sum(order_total) FROM dw.fact_order")[0]
    joined = one(conn, """
        SELECT sum(f.order_total) FROM dw.fact_order f
        LEFT JOIN dw.bridge_order_promotion b ON b.order_id = f.order_id
    """)[0]
    assert joined > true_revenue


def test_aggregating_to_order_grain_keeps_order_key_unique(conn):
    total, distinct, revenue = one(conn, """
        WITH promos_per_order AS (
            SELECT order_id, count(*) AS promotion_count
            FROM dw.bridge_order_promotion GROUP BY order_id
        )
        SELECT count(*), count(DISTINCT f.order_id), sum(f.order_total)
        FROM dw.fact_order f
        LEFT JOIN promos_per_order p ON p.order_id = f.order_id
    """)
    assert total == distinct
    assert revenue == one(conn, "SELECT sum(order_total) FROM dw.fact_order")[0]


def test_bridge_weights_add_up_to_one_per_order(conn):
    assert one(conn, """
        SELECT count(*) FROM (
            SELECT order_id FROM dw.bridge_order_promotion
            GROUP BY order_id HAVING round(sum(allocation_weight), 10) <> 1
        ) t
    """)[0] == 0


def test_allocated_revenue_reconciles(conn):
    allocated, promoted = one(conn, """
        SELECT
            round(sum(f.order_total * b.allocation_weight), 2),
            (SELECT sum(order_total) FROM dw.fact_order
             WHERE order_id IN (SELECT order_id FROM dw.bridge_order_promotion))
        FROM dw.bridge_order_promotion b
        JOIN dw.fact_order f ON f.order_id = b.order_id
    """)
    assert allocated == promoted
