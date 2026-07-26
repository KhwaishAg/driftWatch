-- Core tables for Driftwatch

CREATE TABLE IF NOT EXISTS raw_events (
    event_id        BIGSERIAL PRIMARY KEY,
    entity_id       TEXT NOT NULL,
    entity_type     TEXT NOT NULL CHECK (entity_type IN ('user', 'service_account', 'edge_device')),
    timestamp       TIMESTAMPTZ NOT NULL,
    source_ip       TEXT,
    geo_location    TEXT,
    resource_accessed TEXT,
    auth_method     TEXT,
    auth_success    BOOLEAN,
    session_duration_sec INTEGER,
    command_sequence TEXT,      -- JSON-encoded ordered list of actions
    device_fingerprint TEXT,    -- JSON-encoded {os, mac, protocol}
    -- 'live' covers events created by the dashboard's live demo (Generator page), which are
    -- appended after training and must never be treated as a train/val/test split member.
    split           TEXT CHECK (split IN ('train', 'val', 'test', 'live')),
    created_at      TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_raw_events_entity ON raw_events (entity_id, timestamp);
CREATE INDEX IF NOT EXISTS idx_raw_events_split ON raw_events (split);

-- Ground truth, kept separate from raw_events so inference code never sees it directly
CREATE TABLE IF NOT EXISTS ground_truth_labels (
    event_id        BIGINT PRIMARY KEY REFERENCES raw_events(event_id),
    label           TEXT NOT NULL   -- 'normal' or anomaly_type
);

CREATE TABLE IF NOT EXISTS entity_profiles (
    entity_id       TEXT PRIMARY KEY,
    entity_type     TEXT NOT NULL,
    login_hour_mean FLOAT,
    login_hour_std  FLOAT,
    typical_geos    TEXT,        -- JSON array
    typical_resources TEXT,      -- JSON array
    session_duration_mean FLOAT,
    session_duration_std FLOAT,
    auth_failure_rate FLOAT,
    n_sessions_seen INTEGER DEFAULT 0,
    last_updated    TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS alerts (
    alert_id        BIGSERIAL PRIMARY KEY,
    event_id        BIGINT REFERENCES raw_events(event_id),
    entity_id       TEXT NOT NULL,
    anomaly_score   FLOAT NOT NULL,     -- reconstruction error from sequence model
    predicted_type  TEXT,               -- classifier output
    risk_score      FLOAT,              -- 0-100 combined score
    reason          TEXT,               -- human-readable SHAP-based explanation
    created_at      TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_alerts_risk ON alerts (risk_score DESC);

-- ---------------------------------------------------------------------------
-- Migrations (idempotent — safe to re-run against an existing database)
-- ---------------------------------------------------------------------------

-- CREATE TABLE IF NOT EXISTS above does nothing when raw_events already exists, so a
-- database created before 'live' was added still carries the old 3-value CHECK constraint
-- and rejects live-demo inserts. Drop and re-add it explicitly.
ALTER TABLE raw_events DROP CONSTRAINT IF EXISTS raw_events_split_check;
ALTER TABLE raw_events ADD CONSTRAINT raw_events_split_check
    CHECK (split IN ('train', 'val', 'test', 'live'));

-- Risk-score components, persisted so the Explainability page can show WHY an alert
-- scored what it did rather than only the final number. Each is the 0-100 percentile of
-- that signal against the entity type's normal training distribution.
ALTER TABLE alerts ADD COLUMN IF NOT EXISTS seq_percentile      FLOAT;
ALTER TABLE alerts ADD COLUMN IF NOT EXISTS peak_percentile     FLOAT;
ALTER TABLE alerts ADD COLUMN IF NOT EXISTS channel_percentile  FLOAT;
ALTER TABLE alerts ADD COLUMN IF NOT EXISTS iso_score           FLOAT;
ALTER TABLE alerts ADD COLUMN IF NOT EXISTS baseline_score      FLOAT;
ALTER TABLE alerts ADD COLUMN IF NOT EXISTS channel_top_feature TEXT;
ALTER TABLE alerts ADD COLUMN IF NOT EXISTS channel_z           FLOAT;
-- JSON: [{feature, shap, value}, ...] ranked contribution to the attack-type decision.
ALTER TABLE alerts ADD COLUMN IF NOT EXISTS shap_top            TEXT;
