-- Task 2b: Top 5 pickup zones by total fare
-- "Total fare" is taken as total_amount (what the passenger paid:
-- fare + tips + taxes + tolls). Swap in fare_amount for the meter fare only.
-- Grouped by LocationID as well as the name, because some zone names repeat.
-- Filtered to January 2021, consistent with 2a.

SELECT
    z."LocationID",
    z."Borough",
    z."Zone",
    COUNT(*) AS trips,
    ROUND(SUM(t.total_amount)::numeric, 2) AS total_fare
FROM yellow_taxi_trips t
JOIN zones z
  ON t."PULocationID" = z."LocationID"
WHERE t.tpep_pickup_datetime >= '2021-01-01'
  AND t.tpep_pickup_datetime <  '2021-02-01'
GROUP BY z."LocationID", z."Borough", z."Zone"
ORDER BY total_fare DESC
LIMIT 5;
