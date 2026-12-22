"""Checks each Week 2 query against a simpler, independent calculation.

Needs the Week 1 Postgres running with the taxi data loaded and
sql/00_setup_orders.sql already run. Connection settings come from
environment variables and default to the Week 1 docker-compose values.
"""

import os
from pathlib import Path

import psycopg
import pytest

SQL_DIR = Path(__file__).resolve().parents[1] / "sql"


def read_sql(name: str) -> str:
    return (SQL_DIR / name).read_text()


@pytest.fixture(scope="module")
def conn():
    with psycopg.connect(
        host=os.getenv("PGHOST", "localhost"),
        port=os.getenv("PGPORT", "5432"),
        user=os.getenv("PGUSER", "root"),
        password=os.getenv("PGPASSWORD", "root"),
        dbname=os.getenv("PGDATABASE", "ny_taxi"),
    ) as c:
        yield c


def fetch(conn, sql: str):
    with conn.cursor() as cur:
        cur.execute(sql)
        return cur.fetchall()


# Task 1 -----------------------------------------------------------------

def test_task1_one_row_per_customer(conn):
    rows = fetch(conn, read_sql("task1_first_latest_order.sql"))
    customers = fetch(conn, "SELECT count(DISTINCT customer_id) FROM orders")[0][0]
    assert len(rows) == customers
    assert len({r[0] for r in rows}) == len(rows)


def test_task1_matches_min_and_max_dates(conn):
    rows = fetch(conn, read_sql("task1_first_latest_order.sql"))
    expected = dict(
        (r[0], (r[1], r[2]))
        for r in fetch(
            conn,
            "SELECT customer_id, min(order_date), max(order_date) "
            "FROM orders GROUP BY customer_id",
        )
    )
    for customer_id, first_date, _, latest_date, _ in rows:
        assert (first_date, latest_date) == expected[customer_id]


def test_task1_order_ids_belong_to_those_dates(conn):
    rows = fetch(conn, read_sql("task1_first_latest_order.sql"))
    lookup = {
        r[0]: (r[1], r[2])
        for r in fetch(conn, "SELECT order_id, customer_id, order_date FROM orders")
    }
    for customer_id, first_date, first_id, latest_date, latest_id in rows:
        assert lookup[first_id] == (customer_id, first_date)
        assert lookup[latest_id] == (customer_id, latest_date)


# Task 2 -----------------------------------------------------------------

def test_task2_one_row_per_order(conn):
    rows = fetch(conn, read_sql("task2_latest_version_per_order.sql"))
    orders = fetch(conn, "SELECT count(DISTINCT order_id) FROM raw_orders")[0][0]
    assert len(rows) == orders
    assert len({r[0] for r in rows}) == len(rows)


def test_task2_keeps_latest_updated_at(conn):
    rows = fetch(conn, read_sql("task2_latest_version_per_order.sql"))
    latest = dict(
        fetch(conn, "SELECT order_id, max(updated_at) FROM raw_orders GROUP BY order_id")
    )
    for order_id, _, _, updated_at in rows:
        assert updated_at == latest[order_id]


def test_task2_input_really_has_duplicates(conn):
    total, distinct = fetch(
        conn, "SELECT count(*), count(DISTINCT order_id) FROM raw_orders"
    )[0]
    assert total > distinct


# Task 4 -----------------------------------------------------------------

def test_task4_every_day_of_january(conn):
    rows = fetch(conn, read_sql("task4_running_7day_trips.sql"))
    assert len(rows) == 31


def test_task4_window_equals_manual_sum(conn):
    rows = fetch(conn, read_sql("task4_running_7day_trips.sql"))
    trips = [r[1] for r in rows]
    for i, (_, _, running, days) in enumerate(rows):
        window = trips[max(0, i - 6): i + 1]
        assert running == sum(window)
        assert days == len(window)


def test_task4_daily_total_matches_month(conn):
    rows = fetch(conn, read_sql("task4_running_7day_trips.sql"))
    month = fetch(
        conn,
        "SELECT count(*) FROM yellow_taxi_trips "
        "WHERE tpep_pickup_datetime >= '2021-01-01' "
        "AND tpep_pickup_datetime < '2021-02-01'",
    )[0][0]
    assert sum(r[1] for r in rows) == month
