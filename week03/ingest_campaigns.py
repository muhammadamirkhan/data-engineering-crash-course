"""Load campaigns from a paginated API into Postgres.

- Task 1: reads every page, stops on the last one, and checks that the number
  of records fetched equals the total the API reports.
- Task 2: keeps a high-water mark (the newest updated_at loaded) in etl_state
  and asks the API only for records updated after it on the next run.
- Task 3: retries 429 and 5xx responses with exponential backoff and fails at
  once on any other 4xx.
- Task 4: checks every record for the required fields before anything is
  written, so a renamed field stops the run instead of loading NULLs.
"""

import logging
import time
from datetime import datetime
from pathlib import Path
from typing import Callable

import click
import psycopg
import requests
from psycopg.types.json import Jsonb

log = logging.getLogger("ingest_campaigns")

REQUIRED_FIELDS = ("campaign_id", "name", "channel", "status", "budget", "spend", "updated_at")
CREATE_TABLES_SQL = (Path(__file__).parent / "sql" / "create_tables.sql").read_text()
MAX_PAGES = 10_000  # safety stop in case an API never reports a last page


class ApiError(Exception):
    """The API returned an error we can't or shouldn't retry, or retries ran out."""


class SchemaError(Exception):
    """A record doesn't have the fields the loader expects."""


# ---------------------------------------------------------------- HTTP (Task 3)

def is_retryable(status_code: int) -> bool:
    return status_code == 429 or status_code >= 500


def backoff_delay(attempt: int, base_delay: float, max_delay: float, retry_after: str | None) -> float:
    """Seconds to wait before the next try.

    Honours a numeric Retry-After header when the server sends one, otherwise
    doubles the wait each time: base, 2x base, 4x base ... capped at max_delay.
    """
    if retry_after is not None:
        try:
            return min(float(retry_after), max_delay)
        except ValueError:
            pass
    return min(base_delay * (2 ** attempt), max_delay)


def get_with_retries(
    session: requests.Session,
    url: str,
    params: dict,
    max_retries: int = 5,
    base_delay: float = 1.0,
    max_delay: float = 30.0,
    sleep: Callable[[float], None] = time.sleep,
) -> dict:
    """GET a URL and return its JSON body, retrying only what is worth retrying."""
    for attempt in range(max_retries + 1):
        try:
            resp = session.get(url, params=params, timeout=30)
        except (requests.ConnectionError, requests.Timeout) as exc:
            if attempt == max_retries:
                raise ApiError(f"Gave up after {max_retries} retries: {exc}") from exc
            delay = backoff_delay(attempt, base_delay, max_delay, None)
            log.warning("Network error (%s), retry %d/%d in %.1fs", exc, attempt + 1, max_retries, delay)
            sleep(delay)
            continue

        if 200 <= resp.status_code < 300:
            return resp.json()

        if is_retryable(resp.status_code):
            if attempt == max_retries:
                raise ApiError(f"Gave up after {max_retries} retries: HTTP {resp.status_code} from {url}")
            delay = backoff_delay(attempt, base_delay, max_delay, resp.headers.get("Retry-After"))
            log.warning("HTTP %d, retry %d/%d in %.1fs", resp.status_code, attempt + 1, max_retries, delay)
            sleep(delay)
            continue

        # Any other 4xx means the request itself is wrong (bad parameters, no
        # access, wrong URL). Sending it again gives the same answer, so stop now.
        raise ApiError(f"HTTP {resp.status_code} from {url} is not retryable: {resp.text[:200]}")

    raise AssertionError("unreachable")


# ------------------------------------------------------------ Schema (Task 4)

def validate_records(records: list[dict], page: int) -> None:
    """Raise SchemaError if any record is missing a required field or has it as null."""
    for i, record in enumerate(records):
        missing = [f for f in REQUIRED_FIELDS if record.get(f) is None]
        if missing:
            unexpected = sorted(set(record) - set(REQUIRED_FIELDS))
            raise SchemaError(
                f"Page {page}, record {i}: required field(s) {missing} missing or null. "
                f"Fields not in the expected schema: {unexpected or 'none'}. "
                "The API may have renamed a field. Nothing was written to the database."
            )


# -------------------------------------------------------- Pagination (Task 1)

def fetch_all(
    session: requests.Session,
    api_url: str,
    per_page: int = 50,
    updated_since: datetime | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> tuple[list[dict], int, int]:
    """Read every page. Returns (records, total reported by the API, pages fetched)."""
    records: list[dict] = []
    page = 1
    reported_total = None
    while True:
        params = {"page": page, "per_page": per_page}
        if updated_since is not None:
            params["updated_since"] = updated_since.isoformat()
        body = get_with_retries(session, api_url, params, sleep=sleep)

        data = body["data"]
        validate_records(data, page)
        records.extend(data)
        if reported_total is None:
            reported_total = body["total"]
        total_pages = body["total_pages"]
        if total_pages == 0:
            log.info("No records to fetch")
        else:
            log.info("Page %d of %d: %d records", page, total_pages, len(data))

        if page >= total_pages or not data:
            break
        page += 1
        if page > MAX_PAGES:
            raise ApiError(f"Stopped after {MAX_PAGES} pages: the API never reported a last page")

    if len(records) != reported_total:
        raise ApiError(f"Fetched {len(records)} records but the API reported a total of {reported_total}")
    return records, reported_total, page


# ------------------------------------------------- Postgres and state (Task 2)

def ensure_tables(conn: psycopg.Connection) -> None:
    with conn.cursor() as cur:
        cur.execute(CREATE_TABLES_SQL)
    conn.commit()


def get_high_water_mark(conn: psycopg.Connection, source: str) -> datetime | None:
    with conn.cursor() as cur:
        cur.execute("SELECT high_water_mark FROM etl_state WHERE source = %s", (source,))
        row = cur.fetchone()
    return row[0] if row else None


def parse_ts(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def load(conn: psycopg.Connection, records: list[dict], source: str) -> int:
    """Insert records and move the high-water mark, in one transaction.

    If the insert fails, the state isn't updated either, so the next run
    simply asks for the same records again.
    """
    if not records:
        return 0
    inserted = 0
    with conn.transaction(), conn.cursor() as cur:
        for r in records:
            cur.execute(
                """
                INSERT INTO raw_campaigns (campaign_id, updated_at, payload)
                VALUES (%s, %s, %s)
                ON CONFLICT (campaign_id, updated_at) DO NOTHING
                """,
                (r["campaign_id"], parse_ts(r["updated_at"]), Jsonb(r)),
            )
            inserted += cur.rowcount
        newest = max(parse_ts(r["updated_at"]) for r in records)
        cur.execute(
            """
            INSERT INTO etl_state (source, high_water_mark, updated_at)
            VALUES (%s, %s, now())
            ON CONFLICT (source) DO UPDATE
            SET high_water_mark = GREATEST(etl_state.high_water_mark, EXCLUDED.high_water_mark),
                updated_at = now()
            """,
            (source, newest),
        )
    return inserted


def ingest(
    session: requests.Session,
    conn: psycopg.Connection,
    api_url: str,
    per_page: int = 50,
    source: str = "campaigns",
    full_refresh: bool = False,
    sleep: Callable[[float], None] = time.sleep,
) -> dict:
    """One run: read the state, fetch what's new, load it, return a summary."""
    ensure_tables(conn)
    hwm = None if full_refresh else get_high_water_mark(conn, source)
    log.info("High-water mark before run: %s", hwm or "none (full load)")

    records, reported_total, pages = fetch_all(session, api_url, per_page, hwm, sleep)
    inserted = load(conn, records, source)

    return {
        "high_water_mark_before": hwm,
        "pages_fetched": pages,
        "api_total": reported_total,
        "fetched": len(records),
        "inserted": inserted,
        "high_water_mark_after": get_high_water_mark(conn, source),
    }


@click.command(context_settings={"show_default": True})
@click.option("--api-url", default="http://localhost:8000/campaigns", help="Campaigns endpoint")
@click.option("--per-page", default=50, help="Records per page")
@click.option("--pg-user", default="root")
@click.option("--pg-pass", default="root")
@click.option("--pg-host", default="localhost")
@click.option("--pg-port", default=5432)
@click.option("--pg-db", default="ny_taxi")
@click.option("--full-refresh", is_flag=True, help="Ignore the high-water mark and read everything")
def main(api_url, per_page, pg_user, pg_pass, pg_host, pg_port, pg_db, full_refresh):
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    conninfo = f"host={pg_host} port={pg_port} user={pg_user} password={pg_pass} dbname={pg_db}"
    with requests.Session() as session, psycopg.connect(conninfo) as conn:
        summary = ingest(session, conn, api_url, per_page, full_refresh=full_refresh)
    for key, value in summary.items():
        click.echo(f"{key:<24} {value}")


if __name__ == "__main__":
    main()
