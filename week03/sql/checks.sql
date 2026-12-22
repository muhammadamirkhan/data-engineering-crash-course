-- Quick checks after a load.

-- How many campaign versions are loaded, and the newest updated_at.
SELECT count(*) AS rows_loaded, max(updated_at) AS newest_updated_at
FROM raw_campaigns;

-- The stored high-water mark (should equal newest_updated_at above).
SELECT source, high_water_mark, updated_at AS state_saved_at
FROM etl_state;

-- No required field is NULL.
SELECT count(*) AS rows_with_missing_fields
FROM raw_campaigns
WHERE payload ->> 'campaign_id' IS NULL
   OR payload ->> 'name'        IS NULL
   OR payload ->> 'updated_at'  IS NULL;
