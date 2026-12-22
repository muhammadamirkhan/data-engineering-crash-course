"""Task 2 end to end: run the loader twice against the local mock API and a
real Postgres. The second run must insert zero rows.

Skipped automatically when Postgres isn't reachable. Uses the local mock API
(started in a background thread on a free port), not a live public API.
"""

import os
import threading
from http.server import ThreadingHTTPServer

import psycopg
import pytest
import requests

import ingest_campaigns

CONNINFO = " ".join(
    f"{k}={os.getenv(env, default)}"
    for k, env, default in [
        ("host", "PGHOST", "localhost"),
        ("port", "PGPORT", "5432"),
        ("user", "PGUSER", "root"),
        ("password", "PGPASSWORD", "root"),
        ("dbname", "PGDATABASE", "ny_taxi"),
    ]
)
SOURCE = "campaigns_test"


@pytest.fixture
def conn():
    try:
        c = psycopg.connect(CONNINFO, connect_timeout=3)
    except psycopg.OperationalError:
        pytest.skip("Postgres is not reachable")
    with c:
        ingest_campaigns.ensure_tables(c)
        yield c
        c.execute("DELETE FROM etl_state WHERE source = %s", (SOURCE,))
        c.commit()


@pytest.fixture
def api_url():
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mock_api"))
    import server

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_port}/campaigns"
    httpd.shutdown()


def test_second_run_inserts_zero_rows(conn, api_url):
    conn.execute("DELETE FROM etl_state WHERE source = %s", (SOURCE,))
    conn.commit()

    with requests.Session() as s:
        first = ingest_campaigns.ingest(s, conn, api_url, per_page=50, source=SOURCE)
        second = ingest_campaigns.ingest(s, conn, api_url, per_page=50, source=SOURCE)

    assert first["fetched"] == first["api_total"] > 0
    assert first["high_water_mark_after"] is not None
    assert second["high_water_mark_before"] == first["high_water_mark_after"]
    assert second["fetched"] == 0
    assert second["inserted"] == 0
