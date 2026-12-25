#!/usr/bin/env bash
# Runs every Week 4 step in order against the Week 1 Postgres container.
# Safe to run again: step 1 resets the source data and step 2 rebuilds the warehouse.
set -euo pipefail
cd "$(dirname "$0")"

PSQL="${PSQL:-docker compose -f ../week01/docker-compose.yml exec -T pgdatabase psql -U root -d ny_taxi -v ON_ERROR_STOP=1 -q}"

run() {
    echo
    echo "===== $1: $2"
    $PSQL < "sql/$1"
}

run 01_source_data.sql          "create the e-commerce source data"
run 02_star_schema.sql          "create the star schema"
run 03_load_dimensions.sql      "load dimensions"
run 04_load_fact.sql            "load the order-line fact"
run 05_checks_star_schema.sql   "Task 2 checks"
run 06_scd2_customer_moves.sql  "customer 7 moves region and places a new order"
run 03_load_dimensions.sql      "load dimensions after the move"
run 04_load_fact.sql            "load the new order"
run 03_load_dimensions.sql      "RERUN dimensions: must add 0 rows"
run 04_load_fact.sql            "RERUN fact: must add 0 rows"
run 07_checks_scd2.sql          "Task 3 checks"
run 08_promotions_fanout.sql    "Task 4: fan-out and fixes"
