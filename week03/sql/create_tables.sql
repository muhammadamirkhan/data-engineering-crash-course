-- Week 3 tables. The loader also creates them on startup (same statements),
-- so running this file by hand is optional.

-- Raw landing table: one row per campaign version as the API returned it.
-- payload keeps the full JSON so nothing from the source is lost.
CREATE TABLE IF NOT EXISTS raw_campaigns (
    campaign_id  bigint       NOT NULL,
    updated_at   timestamptz  NOT NULL,
    payload      jsonb        NOT NULL,
    loaded_at    timestamptz  NOT NULL DEFAULT now(),
    PRIMARY KEY (campaign_id, updated_at)
);

-- State table: the high-water mark per source.
CREATE TABLE IF NOT EXISTS etl_state (
    source           text PRIMARY KEY,
    high_water_mark  timestamptz NOT NULL,
    updated_at       timestamptz NOT NULL DEFAULT now()
);
