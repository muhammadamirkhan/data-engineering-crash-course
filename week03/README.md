# Week 03: Python for Data

A Python loader that reads every page of a campaigns API into Postgres. It loads only new records on later runs (high-water mark), retries temporary API failures with exponential backoff, and stops with a clear error when the API's schema changes.

> **AI assistance:** this week's code, tests and README were built with help from Claude (Anthropic's AI assistant).

## What was done

| Task | Where | What it does |
|---|---|---|
| 1. Pagination | `fetch_all()` in `ingest_campaigns.py` | Requests page 1, 2, 3 ... until `page >= total_pages`, then checks that records fetched = `total` reported by the API. A mismatch raises an error. |
| 2. High-water mark | `etl_state` table, `get_high_water_mark()`, `load()` | Stores the newest `updated_at` loaded. The next run sends it as `updated_since`, so only newer records come back. Rows and state are saved in one transaction. |
| 3. Retries | `get_with_retries()` | 429 and 5xx (and network errors): retry with waits of 1s, 2s, 4s, 8s, 16s (capped at 30s, `Retry-After` respected). Any other 4xx: fail immediately. |
| 4. Schema change | `validate_records()` | Every record on every page is checked for the required fields before anything is written. `campaign_id` renamed to `campaignId` stops the run with a message naming both fields. |
| API | `mock_api/server.py` | A local campaigns API (237 records, fixed seed) with pagination, `total`, `updated_since`, and optional simulated 429 and 503 errors. |
| SQL | `sql/create_tables.sql`, `sql/checks.sql` | `raw_campaigns` (raw JSON payload per campaign version) and `etl_state`, plus post-load checks. |
| Tests | `tests/` | 23 tests. The retry, pagination and schema tests use mocked HTTP responses (`responses` library), so they make no network calls. One end-to-end test runs the loader twice against the local mock API and Postgres, and skips itself if Postgres isn't running. |

**Why a local API:** I didn't find a free public API with paginated campaign data (the `campaign_id` field in Task 4). The mock behaves like a typical paginated REST API, and the loader takes any URL with `--api-url`.

## How to run

Prerequisite: the Week 1 Postgres (see `week01/README.md`).

```bash
# 1. Start Postgres from Week 1
cd week01
docker compose up -d
cd ../week03

# 2. Install dependencies
uv sync

# 3. Start the API (terminal 1, leave it running)
uv run python mock_api/server.py

# 4. Load twice (terminal 2)
uv run python ingest_campaigns.py   # first run: full load
uv run python ingest_campaigns.py   # second run: inserts 0 rows

# 5. Check the tables
docker compose -f ../week01/docker-compose.yml exec -T pgdatabase psql -U root -d ny_taxi < sql/checks.sql

# 6. Tests
uv run pytest -q
```

To watch the retries live, stop the API and start it with errors switched on:
```bash
RATE_LIMIT_FIRST=1 FAIL_FIRST=2 uv run python mock_api/server.py
uv run python ingest_campaigns.py --full-refresh
```

Loader options (`uv run python ingest_campaigns.py --help`): `--api-url`, `--per-page` (default 50), `--pg-user`, `--pg-pass`, `--pg-host`, `--pg-port`, `--pg-db` (Week 1 defaults), `--full-refresh`.

## Results

### Task 1: every page, then stop (first run)
```
INFO High-water mark before run: none (full load)
INFO Page 1 of 5: 50 records
INFO Page 2 of 5: 50 records
INFO Page 3 of 5: 50 records
INFO Page 4 of 5: 50 records
INFO Page 5 of 5: 37 records
pages_fetched            5
api_total                237
fetched                  237
inserted                 237
high_water_mark_after    2026-11-29 21:33:00+00:00
```
The loop stops after page 5 of 5 (no request for page 6), and 237 fetched = 237 reported by the API. `test_reads_every_page_and_stops_on_the_last` proves the same with mocked pages and checks that exactly 3 requests are made for 5 records at 2 per page.

### Task 2: second run inserts zero rows
```
INFO High-water mark before run: 2026-11-29 21:33:00+00:00
INFO No records to fetch
fetched                  0
inserted                 0
high_water_mark_after    2026-11-29 21:33:00+00:00
```
`sql/checks.sql` after both runs: 237 rows in `raw_campaigns`, high-water mark = newest `updated_at`, 0 rows with missing fields. `test_second_run_inserts_zero_rows` repeats this automatically.

Even a `--full-refresh` run inserts 0 rows here, because the primary key `(campaign_id, updated_at)` with `ON CONFLICT DO NOTHING` makes reloading the same records harmless.

### Task 3: retries
With the API set to fail the first three requests:
```
WARNING HTTP 429, retry 1/5 in 1.0s
WARNING HTTP 503, retry 2/5 in 2.0s
WARNING HTTP 503, retry 3/5 in 4.0s
INFO Page 1 of 5: 50 records
...
```
Tests in `tests/test_retries.py` (all mocked, and `sleep` is replaced so they run instantly):

| Test | Proves |
|---|---|
| `test_429_is_retried_then_succeeds` | 429, 429, 200: success after waits of 1s and 2s |
| `test_5xx_is_retried_then_succeeds` | 500, 502, 503 and 504 are retried |
| `test_retry_after_header_is_respected` | `Retry-After: 7` waits 7s |
| `test_gives_up_after_max_retries` | 503 every time: 1 try + 3 retries, then a clear error |
| `test_other_4xx_fails_immediately` | 400, 401, 403, 404, 422: exactly 1 request, no waiting |
| `test_connection_error_is_retried` | a dropped connection is retried like a 5xx |
| `test_backoff_is_capped` | waits go 1, 2, 4, 8, 16, then stay at 30 |

### Task 4: renamed field
`tests/test_schema.py` mocks a page where one record has `campaignId` instead of `campaign_id`. The run stops with:
```
SchemaError: Page 1, record 1: required field(s) ['campaign_id'] missing or null.
Fields not in the expected schema: ['campaignId']. The API may have renamed a field.
Nothing was written to the database.
```
`test_nothing_is_written_when_schema_breaks` puts the rename on page 2 after a valid page 1, and checks that the load step is never called. All pages are validated before the first insert.

**Why a silent NULL is worse than a failed run:**
A failed run is loud and cheap. Someone is alerted the same day, the cause is in the error message, the bad data never reaches the warehouse, and the fix is to update one field name and rerun. A silent NULL looks like success. The job is green, but every new row has no `campaign_id`, so joins to campaigns drop those rows and spend per campaign quietly falls. Nobody notices until a person questions a dashboard days or weeks later. By then the wrong numbers have been used in decisions, the NULL rows have spread into downstream tables, and the cleanup means finding and reloading every affected run. In this design, a wrong row is also hard to fix afterwards because the high-water mark has already moved past it. A failed run loses a few hours; a silent NULL loses trust in the data.

## What broke (and the fixes)

- **The API's `+` in the timestamp.** The high-water mark is sent as `2026-11-29T21:33:00+00:00`. A `+` typed by hand into a URL means a space, so the API would fail to parse it. Passing it through `requests`' `params` encodes it correctly (`%2B`).
- **Equal timestamps at the high-water mark.** The API returns records with `updated_at` strictly after the mark. A record that arrives later with exactly the same `updated_at` as the mark would be skipped. It's rare with second-level timestamps, but a safer version would re-read a small overlap window and rely on `ON CONFLICT` to ignore duplicates.
- **Page-by-page validation wasn't enough on its own.** Checking each page and inserting it straight away would load page 1 and then fail on page 2, leaving a half-loaded run. Now all pages are fetched and validated first, then inserted in one transaction together with the state update.
- **Offset pagination can shift.** If records change while the loader is paging, a record can move between pages and be skipped or read twice. The total check catches a mismatch. Sorting by `(updated_at, campaign_id)` and the primary key keep reruns safe.
- **Retrying every 4xx would hide bugs.** A 401 or 404 never fixes itself, so retrying only delays the failure. Only 429 and 5xx are treated as temporary.

## Reflection

_To be written._
