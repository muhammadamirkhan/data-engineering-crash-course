-- Task 3: EXPLAIN ANALYZE on a filter by PULocationID, before and after an index.
--   138 = LaGuardia Airport: about 17k of 1.37M trips (about 1.2%)
--   1   = Newark Airport:    53 trips (very selective)
-- Running both values shows that how much an index helps depends on
-- how many rows the filter returns. Plans are saved in ../plans/.

-- Clean start, so "before" really has no index.
DROP INDEX IF EXISTS idx_trips_pulocationid;
ANALYZE yellow_taxi_trips;

-- BEFORE
EXPLAIN ANALYZE
SELECT tpep_pickup_datetime, trip_distance, total_amount
FROM yellow_taxi_trips
WHERE "PULocationID" = 138;

EXPLAIN ANALYZE
SELECT tpep_pickup_datetime, trip_distance, total_amount
FROM yellow_taxi_trips
WHERE "PULocationID" = 1;

-- Add the index
CREATE INDEX idx_trips_pulocationid ON yellow_taxi_trips ("PULocationID");
ANALYZE yellow_taxi_trips;

-- AFTER
EXPLAIN ANALYZE
SELECT tpep_pickup_datetime, trip_distance, total_amount
FROM yellow_taxi_trips
WHERE "PULocationID" = 138;

EXPLAIN ANALYZE
SELECT tpep_pickup_datetime, trip_distance, total_amount
FROM yellow_taxi_trips
WHERE "PULocationID" = 1;
