-- Task 2d: Average tip for trips where tip is not NULL
-- AVG() already skips NULLs; the WHERE clause makes the intent explicit
-- and keeps the result unchanged if the query is extended later.

SELECT
    COUNT(*) AS trips_with_tip_value,
    ROUND(AVG(tip_amount)::numeric, 2) AS avg_tip
FROM yellow_taxi_trips
WHERE tip_amount IS NOT NULL;
