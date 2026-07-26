"""
Human-readable alert reasons.

A SOC analyst should not have to read a SHAP array. This module converts numeric
attributions into short sentences of the form the brief asks for:

    "flagged due to geo-velocity + new device fingerprint"

Two sources of explanation are combined:
  1. Classifier SHAP values  -> why this attack *type* was chosen.
  2. Detector feature errors -> why the event was flagged as anomalous at all.
"""
from models.features import FEATURE_LABELS

# Thresholds above which a raw feature value is worth mentioning in plain language.
NOTABLE = {
    "geo_velocity_kmh": 900,        # faster than a commercial flight
    "ip_entity_fanout_1h": 5,
    "entity_failure_rate_24h": 0.3,
    "resource_novelty": 0.5,
    "fingerprint_mismatch": 0.5,
    "auth_failed": 0.5,
    "is_off_hours": 0.5,
    "is_new_geo": 0.5,
    "hour_deviation": 3.0,
    "duration_zscore": 3.0,
    "cmd_seq_len": 4,
    "is_cold_start": 0.5,
}

# Richer phrasing for the features that carry the most analyst meaning.
PHRASES = {
    "geo_velocity_kmh": lambda v: f"implausible travel speed ({v:,.0f} km/h)",
    "ip_entity_fanout_1h": lambda v: f"source IP hit {int(v)} accounts in 1h",
    "entity_failure_rate_24h": lambda v: f"{v*100:.0f}% auth failure rate (24h)",
    "resource_novelty": lambda v: f"{v*100:.0f}% of resources never accessed before",
    "fingerprint_mismatch": lambda v: "device fingerprint differs from history",
    "auth_failed": lambda v: "authentication failed",
    "is_off_hours": lambda v: "access outside normal hours",
    "is_new_geo": lambda v: "first access from this location",
    "hour_deviation": lambda v: f"login hour {v:.1f}σ from entity norm",
    "duration_zscore": lambda v: f"session length {v:.1f}σ from entity norm",
    "cmd_seq_len": lambda v: f"{int(v)}-step privileged command sequence",
    "is_cold_start": lambda v: "entity has little/no behavioral history",
}


def describe_feature(name: str, value: float) -> str:
    if name in PHRASES:
        return PHRASES[name](value)
    return FEATURE_LABELS.get(name, name.replace("_", " "))


def build_reason(top_features, feature_values, max_reasons: int = 3) -> str:
    """Compose an alert reason from ranked (feature_name, attribution) pairs.

    Only features whose *actual value* is notable get mentioned, so we never tell an
    analyst something was "flagged due to failed authentication" when auth succeeded.
    """
    parts = []
    for name, _attr in top_features:
        val = float(feature_values.get(name, 0) or 0)
        threshold = NOTABLE.get(name)
        if threshold is not None and val < threshold:
            continue
        parts.append(describe_feature(name, val))
        if len(parts) >= max_reasons:
            break

    if not parts:
        # Nothing individually notable — the sequence model saw an unusual *combination*.
        return "unusual combination of behavior vs. this entity's normal pattern"
    return "flagged due to " + " + ".join(parts)


def risk_band(score: float) -> str:
    if score >= 80:
        return "Critical"
    if score >= 60:
        return "High"
    if score >= 40:
        return "Medium"
    return "Low"
