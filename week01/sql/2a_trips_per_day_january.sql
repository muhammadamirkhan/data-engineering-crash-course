-- Task 2a: Trips per day for January 2021
-- The pickup time defines the day of the trip.
-- Filtered to January 2021 because the source file contains some
-- out-of-range dates (e.g. 2008, 2009) from faulty taxi meters.

SELECT
    CAST(tpep_pickup_datetime AS DATE) AS trip_day,
    COUNT(*) AS trips
FROM yellow_taxi_trips
WHERE tpep_pickup_datetime >= '2021-01-01'
  AND tpep_pickup_datetime <  '2021-02-01'
GROUP BY trip_day
ORDER BY trip_day;
