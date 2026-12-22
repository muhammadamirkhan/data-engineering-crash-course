-- Task 4: running 7-day total of trips per day (January 2021).
--
-- Step 1 (calendar): one row for every day of the month, so a day with no
--   trips still appears with 0. Without it, "6 PRECEDING" would count back
--   6 rows, not 6 days, whenever a day is missing.
-- Step 2 (daily): trips per pickup day. The half-open range on the timestamp
--   keeps all of 31 January and drops the dirty dates outside the month.
-- Step 3: SUM over the current day and the 6 rows before it.
--   The first 6 days have fewer than 7 days in the window; days_in_window
--   shows that so the partial totals are not mistaken for full weeks.

WITH calendar AS (
    SELECT d::date AS trip_day
    FROM generate_series(DATE '2021-01-01', DATE '2021-01-31', INTERVAL '1 day') AS d
),
daily AS (
    SELECT
        tpep_pickup_datetime::date AS trip_day,
        COUNT(*)                   AS trips
    FROM yellow_taxi_trips
    WHERE tpep_pickup_datetime >= '2021-01-01'
      AND tpep_pickup_datetime <  '2021-02-01'
    GROUP BY 1
)
SELECT
    c.trip_day,
    COALESCE(d.trips, 0) AS trips,
    SUM(COALESCE(d.trips, 0)) OVER (
        ORDER BY c.trip_day
        ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
    ) AS running_7day_trips,
    COUNT(*) OVER (
        ORDER BY c.trip_day
        ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
    ) AS days_in_window
FROM calendar c
LEFT JOIN daily d ON d.trip_day = c.trip_day
ORDER BY c.trip_day;
