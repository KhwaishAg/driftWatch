-- Core tables for SentinelAI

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
    split           TEXT CHECK (split IN ('train', 'val', 'test')),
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
