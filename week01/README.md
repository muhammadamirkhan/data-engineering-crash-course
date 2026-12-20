# Week 01: Docker, Postgres, SQL and Git

Postgres and pgAdmin run in Docker Compose. A Dockerized Python script loads the
NYC yellow taxi data for January 2021 (1,369,765 trips) plus the taxi zone lookup,
and SQL queries answer the Week 1 questions.

## What was done

| Task | Where |
|---|---|
| 1. Docker Compose with Postgres + pgAdmin, data on a named volume, proof it survives `down`/`up` | `docker-compose.yml`, [proof below](#task-1-proof-that-data-survives-down-then-up) |
| 2. SQL answers, one file per question | `sql/` |
| 3. `COUNT(*)` vs `COUNT(passenger_count)` | [below](#task-3-count-vs-countpassenger_count) |
| 4. Git hygiene: meaningful commits, `.gitignore` for data files and `.env` | commit history, `../.gitignore` |

Folder layout:

```
week01/
├── docker-compose.yml   Postgres + pgAdmin
├── ingest/              ingestion script, zones loader, Dockerfile, uv project
├── sql/                 Task 2 queries
└── tests/               tests for the ingestion column types
```

## How to run it

Requirements: Docker (with Compose), [uv](https://docs.astral.sh/uv/), and a bash shell
(Linux, macOS or WSL). All commands run from `week01/` unless noted.

**1. Start Postgres and pgAdmin**

```bash
docker compose up -d
docker compose ps
```

pgAdmin is at http://localhost:8085 (login `admin@admin.com` / `root`).
To browse the database, register a server with host `pgdatabase`, port `5432`, user `root`, password `root`.
These credentials are for a local practice setup only.

**2. Download the data** (data files are not committed)

```bash
cd ingest
curl -L -O https://github.com/DataTalksClub/nyc-tlc-data/releases/download/yellow/yellow_tripdata_2021-01.csv.gz
curl -L -O https://github.com/DataTalksClub/nyc-tlc-data/releases/download/misc/taxi_zone_lookup.csv
```

**3. Load the taxi trips** (runs in a container on the Compose network)

```bash
docker build -t taxi_ingest:v001 .
docker run -it --rm \
  --network=week01_default \
  -v "$(pwd)":/data \
  taxi_ingest:v001 \
    --pg-host=pgdatabase \
    --pg-db=ny_taxi \
    --target-table=yellow_taxi_trips \
    --url=/data/yellow_tripdata_2021-01.csv.gz
```

Expected: `Done: 1369765 rows loaded into yellow_taxi_trips`

**4. Load the zones** (runs on the host, so it connects through `localhost:5432`)

```bash
uv sync
uv run python load_zones.py
cd ..
```

Expected: `Loaded 265 zones`

**5. Run the Task 2 queries**

```bash
for f in sql/*.sql; do
  echo "=== $f ==="
  docker compose exec -T pgdatabase psql -U root -d ny_taxi < "$f"
done
```

**6. Run the tests**

```bash
cd ingest
uv run pytest ../tests -v
```

**7. Stop**

```bash
docker compose down      # keeps the data volume
```

`docker compose down -v` also deletes the volume and the loaded data.

## Task 1: proof that data survives down then up

Row count before, then `down`, then `up`, then the count again:

```text
$ docker compose exec pgdatabase psql -U root -d ny_taxi -c "SELECT COUNT(*) FROM yellow_taxi_trips;"
  count
---------
 1369765
(1 row)

$ docker compose down
 ✔ Container week01-pgdatabase-1 Removed
 ✔ Container week01-pgadmin-1    Removed
 ✔ Network week01_default        Removed

$ docker compose ps
NAME      IMAGE     COMMAND   SERVICE   CREATED   STATUS    PORTS

$ docker volume ls
DRIVER    VOLUME NAME
local     week01_ny_taxi_postgres_data
local     week01_pgadmin_data

$ docker compose up -d
 ✔ Network week01_default        Created
 ✔ Container week01-pgdatabase-1 Started
 ✔ Container week01-pgadmin-1    Started

$ docker compose exec pgdatabase psql -U root -d ny_taxi -c "SELECT COUNT(*) FROM yellow_taxi_trips;"
  count
---------
 1369765
(1 row)
```

`docker compose ps` is empty after `down`, so the containers were destroyed.
The volume `week01_ny_taxi_postgres_data` is still listed, and the new container
finds the same 1,369,765 rows in it.

## Task 2: SQL answers

| Question | File | Notes |
|---|---|---|
| (a) Trips per day for January | `sql/2a_trips_per_day_january.sql` | Day = pickup date. Filtered to January 2021 because the file contains a few out-of-range dates (e.g. 2008, 2009). |
| (b) Top 5 pickup zones by total fare | `sql/2b_top5_pickup_zones_by_fare.sql` | "Total fare" = `total_amount`. Joined to `zones` on `PULocationID`. |
| (c) Trips with a NULL `passenger_count` | `sql/2c_null_passenger_count.sql` | Returns 98,352. |
| (d) Average tip where tip is not NULL | `sql/2d_avg_tip_not_null.sql` | `tip_amount` has no NULLs in this file, so the filter removes no rows. `AVG` would skip NULLs anyway. |

## Task 3: COUNT(*) vs COUNT(passenger_count)

`COUNT(*)` counts every row in the table, while `COUNT(passenger_count)` only counts rows where the `passenger_count` column has a value, so rows where it is NULL are skipped. In our January 2021 data, `COUNT(*)` returned 1,369,765 and `COUNT(passenger_count)` returned 1,271,413, and the difference of 98,352 matches the number of NULL rows found in Task 2c.

## What broke

- **Images would not download in WSL** (`error getting credentials`). Docker Desktop's credential helper (`credsStore: desktop.exe`) can't run from WSL. Fixed by removing that line from `~/.docker/config.json`.
- **`uv sync --locked` failed in the Docker build** (`Expected a Python module at: src/pipeline/__init__.py`). uv treated the project as a package. Fixed with `package = false` under `[tool.uv]`, then `uv lock`.
- **`Current directory does not exist`** in the WSL terminal while working on the D: drive. The shell lost its folder reference. Fixed by `cd`-ing back into the folder.
- **Database `ny_taxi` did not exist.** An early run initialized the volume without `POSTGRES_DB`, and those variables only apply on the first start of an empty volume. Fixed by creating the database.
- **Data seemed to disappear after moving to Compose.** Compose prefixes volume names with the project folder, so it started with new, empty volumes. Reloaded the data.
- **Empty `docker-compose.yml`.** A blank file with the same name took priority over the copied one. Fixed by replacing it.
- **Data files showed up in `git status`.** The first `.gitignore` had no data patterns. Caught with `git add --dry-run` before committing, then fixed.
- **`pgcli` could not connect** (`no pq wrapper available`). Fixed by adding `psycopg[binary]`.

## Reflection

<!-- Write these five lines yourself, in your own words. -->

- What was hard: shell & docker both
- What I would do differently: look for best practices even more
- Question for the mentor: not a question but a thank you for all the efforts
