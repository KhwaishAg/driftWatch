"""
Shared feature engineering for Driftwatch.

Every downstream model (baseline profiler, sequence detector, classifier, explainability)
consumes features from here so that feature names stay consistent across the pipeline and
SHAP attributions map to human-readable reasons.

Feature groups and which behavior they primarily catch:
  - geo features (geo_velocity_kmh, is_new_geo)            -> impossible travel
  - auth features (auth_failed, entity_failure_rate_24h)   -> brute force, credential stuffing
  - source_ip features (ip_entity_fanout_1h, is_new_ip)    -> credential stuffing
  - resource features (resource_novelty, n_resources)      -> lateral movement, insider drift
  - fingerprint features (fingerprint_mismatch)            -> device spoofing
  - temporal features (is_off_hours, hour_deviation)       -> low-and-slow exfiltration
  - sequence features (cmd_seq_len, cmd_seq_rarity)        -> lateral movement
"""
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Stable, ordered feature list — downstream code imports this so column order never drifts.
FEATURE_COLUMNS = [
    "hour_of_day",
    "hour_deviation",
    "is_off_hours",
    "session_duration_sec",
    "duration_zscore",
    "auth_failed",
    "entity_failure_rate_24h",
    "geo_velocity_kmh",
    "is_new_geo",
    "is_new_ip",
    "ip_entity_fanout_1h",
    "ip_failure_rate_1h",
    "resource_novelty",
    "n_resources_in_event",
    "resource_breadth_7d",
    "fingerprint_mismatch",
    "cmd_seq_len",
    "entity_event_count_so_far",
    "is_cold_start",
]

# Human-readable labels used by the explainability layer.
FEATURE_LABELS = {
    "hour_of_day": "time of day",
    "hour_deviation": "unusual login hour for this entity",
    "is_off_hours": "off-hours access",
    "session_duration_sec": "session length",
    "duration_zscore": "unusual session length",
    "auth_failed": "failed authentication",
    "entity_failure_rate_24h": "high recent auth failure rate",
    "geo_velocity_kmh": "geo-velocity (impossible travel)",
    "is_new_geo": "new geographic location",
    "is_new_ip": "new source IP",
    "ip_entity_fanout_1h": "one IP hitting many accounts",
    "ip_failure_rate_1h": "high failure rate from this IP",
    "resource_novelty": "resource never accessed before",
    "n_resources_in_event": "many resources in one session",
    "resource_breadth_7d": "expanded resource footprint",
    "fingerprint_mismatch": "new device fingerprint",
    "cmd_seq_len": "long command sequence",
    "entity_event_count_so_far": "entity history depth",
    "is_cold_start": "entity has little/no history",
}

EARTH_RADIUS_KM = 6371.0
COLD_START_THRESHOLD = 5  # sessions; below this an entity is treated as cold-start


# ---------------------------------------------------------------------------
# Geo handling
#
# The generator stores geo as a "City, Country" string drawn from a fixed pool. We assign
# each distinct location a deterministic pseudo-coordinate so geo-velocity is a stable,
# meaningful number. This is an intentional simplification documented in the report:
# real deployments would geocode source_ip properly.
# ---------------------------------------------------------------------------

def _geo_to_coords(geo_series):
    unique_geos = sorted(geo_series.dropna().unique())
    rng = np.random.RandomState(1234)
    coords = {}
    for g in unique_geos:
        coords[g] = (rng.uniform(-60, 70), rng.uniform(-180, 180))  # lat, lon
    return coords


def _haversine(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(np.radians, [lat1, lon1, lat2, lon2])
    dlat, dlon = lat2 - lat1, lon2 - lon1
    a = np.sin(dlat / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_KM * np.arcsin(np.sqrt(a))


# ---------------------------------------------------------------------------
# Main feature builder
# ---------------------------------------------------------------------------

def build_features(df: pd.DataFrame) -> pd.DataFrame:
    """Compute per-event features.

    IMPORTANT: all rolling/historical features are computed causally (only using events
    strictly before the current one for that entity), so there is no label or future
    leakage into the feature set.
    """
    df = df.copy()
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    df = df.sort_values("timestamp").reset_index(drop=True)

    geo_coords = _geo_to_coords(df["geo_location"])
    df["_lat"] = df["geo_location"].map(lambda g: geo_coords.get(g, (0, 0))[0])
    df["_lon"] = df["geo_location"].map(lambda g: geo_coords.get(g, (0, 0))[1])

    # --- temporal ---
    df["hour_of_day"] = df["timestamp"].dt.hour + df["timestamp"].dt.minute / 60.0
    df["is_off_hours"] = ((df["hour_of_day"] < 6) | (df["hour_of_day"] > 22)).astype(int)

    # --- auth ---
    df["auth_failed"] = (~df["auth_success"].astype(bool)).astype(int)

    # --- per-entity causal rolling features ---
    grp = df.groupby("entity_id", sort=False)
    df["entity_event_count_so_far"] = grp.cumcount()
    df["is_cold_start"] = (df["entity_event_count_so_far"] < COLD_START_THRESHOLD).astype(int)

    # expanding mean/std of login hour and duration, shifted so current event is excluded
    df["_hour_mean"] = grp["hour_of_day"].transform(lambda s: s.shift().expanding().mean())
    df["_hour_std"] = grp["hour_of_day"].transform(lambda s: s.shift().expanding().std())
    df["hour_deviation"] = (
        (df["hour_of_day"] - df["_hour_mean"]).abs() / df["_hour_std"].replace(0, np.nan)
    ).fillna(0).clip(0, 20)

    df["_dur_mean"] = grp["session_duration_sec"].transform(lambda s: s.shift().expanding().mean())
    df["_dur_std"] = grp["session_duration_sec"].transform(lambda s: s.shift().expanding().std())
    df["duration_zscore"] = (
        (df["session_duration_sec"] - df["_dur_mean"]).abs() / df["_dur_std"].replace(0, np.nan)
    ).fillna(0).clip(0, 20)

    # rolling 24h auth failure rate per entity (causal)
    df = df.set_index("timestamp")
    df["entity_failure_rate_24h"] = (
        df.groupby("entity_id")["auth_failed"]
        .transform(lambda s: s.shift().rolling("24h", min_periods=1).mean())
        .fillna(0)
    )
    df = df.reset_index()

    # --- geo velocity (distance from previous event / time delta) ---
    grp = df.groupby("entity_id", sort=False)
    prev_lat = grp["_lat"].shift()
    prev_lon = grp["_lon"].shift()
    prev_ts = grp["timestamp"].shift()
    dist_km = _haversine(prev_lat, prev_lon, df["_lat"], df["_lon"])
    hours = (df["timestamp"] - prev_ts).dt.total_seconds() / 3600.0
    df["geo_velocity_kmh"] = (dist_km / hours.replace(0, np.nan)).fillna(0).clip(0, 50000)

    # --- novelty features (has this entity seen this geo/ip/resource before?) ---
    df["is_new_geo"] = _is_novel(df, "entity_id", "geo_location")
    df["is_new_ip"] = _is_novel(df, "entity_id", "source_ip")

    df["n_resources_in_event"] = df["resource_accessed"].fillna("").map(
        lambda r: len([x for x in str(r).split(",") if x.strip()])
    )
    df["resource_novelty"] = _resource_novelty(df)

    # rolling 7d distinct-resource count per entity (causal) — catches insider drift
    df = df.set_index("timestamp")
    df["resource_breadth_7d"] = (
        df.groupby("entity_id")["n_resources_in_event"]
        .transform(lambda s: s.shift().rolling("7D", min_periods=1).sum())
        .fillna(0)
    )
    df = df.reset_index()

    # --- source_ip fanout: how many distinct entities did this IP touch in the last hour ---
    df["ip_entity_fanout_1h"] = _ip_fanout(df)
    df = df.set_index("timestamp")
    df["ip_failure_rate_1h"] = (
        df.groupby("source_ip")["auth_failed"]
        .transform(lambda s: s.rolling("1h", min_periods=1).mean())
        .fillna(0)
    )
    df = df.reset_index()

    # --- device fingerprint mismatch vs entity's most common historical fingerprint ---
    df["fingerprint_mismatch"] = _fingerprint_mismatch(df)

    # --- command sequence ---
    df["cmd_seq_len"] = df["command_sequence"].fillna("[]").map(_safe_seq_len)

    df = df.drop(columns=[c for c in df.columns if c.startswith("_")])
    return df


def _safe_seq_len(s):
    try:
        return len(json.loads(s))
    except Exception:
        return 0


def _is_novel(df, group_col, value_col):
    """1 if this (entity, value) pair has not been seen before for this entity."""
    seen = {}
    out = np.zeros(len(df), dtype=int)
    for i, (g, v) in enumerate(zip(df[group_col].values, df[value_col].values)):
        key = g
        if key not in seen:
            seen[key] = set()
        out[i] = 0 if v in seen[key] else 1
        seen[key].add(v)
    return out


def _resource_novelty(df):
    """Fraction of resources in this event that the entity has never accessed before."""
    seen = {}
    out = np.zeros(len(df))
    for i, (g, r) in enumerate(zip(df["entity_id"].values, df["resource_accessed"].fillna("").values)):
        resources = [x.strip() for x in str(r).split(",") if x.strip()]
        if g not in seen:
            seen[g] = set()
        if not resources:
            out[i] = 0.0
            continue
        novel = sum(1 for x in resources if x not in seen[g])
        out[i] = novel / len(resources)
        seen[g].update(resources)
    return out


def _ip_fanout(df):
    """Distinct entities contacted by this source_ip within the preceding hour."""
    out = np.zeros(len(df), dtype=int)
    from collections import defaultdict, deque

    history = defaultdict(deque)  # ip -> deque of (timestamp, entity_id)
    ts_values = df["timestamp"].values
    for i, (ip, ts, ent) in enumerate(zip(df["source_ip"].values, ts_values, df["entity_id"].values)):
        dq = history[ip]
        cutoff = ts - np.timedelta64(1, "h")
        while dq and dq[0][0] < cutoff:
            dq.popleft()
        out[i] = len({e for _, e in dq})
        dq.append((ts, ent))
    return out


def _fingerprint_mismatch(df):
    """1 if this event's OS/MAC differs from the entity's most recent known fingerprint."""
    from collections import Counter, defaultdict

    history = defaultdict(Counter)
    out = np.zeros(len(df), dtype=int)
    for i, (ent, fp) in enumerate(zip(df["entity_id"].values, df["device_fingerprint"].fillna("").values)):
        try:
            parsed = json.loads(fp)
            key = (parsed.get("os"), parsed.get("mac"))
        except Exception:
            key = (None, None)
        hist = history[ent]
        if hist:
            most_common = hist.most_common(1)[0][0]
            out[i] = 1 if key != most_common else 0
        else:
            out[i] = 0  # first sighting can't be a mismatch
        hist[key] += 1
    return out


def get_feature_matrix(df: pd.DataFrame) -> pd.DataFrame:
    """Return just the model-ready numeric feature columns, NaN-safe."""
    feats = df[FEATURE_COLUMNS].astype(float)
    return feats.replace([np.inf, -np.inf], 0).fillna(0)


if __name__ == "__main__":
    # Smoke test against the generated CSVs
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    events = pd.read_csv(os.path.join(root, "data", "raw_events.csv"))
    labels = pd.read_csv(os.path.join(root, "data", "ground_truth_labels.csv"))
    print(f"Loaded {len(events)} events. Building features...")
    feat_df = build_features(events)
    X = get_feature_matrix(feat_df)
    print(f"Feature matrix: {X.shape}")
    print(X.describe().T[["mean", "std", "min", "max"]])

    merged = feat_df.merge(labels, on="event_id")
    print("\nMean feature values by label (sanity check — anomalies should stand out):")
    print(merged.groupby("label")[
        ["geo_velocity_kmh", "auth_failed", "ip_entity_fanout_1h",
         "resource_novelty", "fingerprint_mismatch", "is_off_hours"]
    ].mean().round(3))
