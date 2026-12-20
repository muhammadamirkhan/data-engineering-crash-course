-- Task 2c: Number of trips with a NULL passenger_count
-- NULL must be tested with IS NULL; "= NULL" never matches anything.

SELECT COUNT(*) AS trips_with_null_passenger_count
FROM yellow_taxi_trips
WHERE passenger_count IS NULL;
