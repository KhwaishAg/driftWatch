"""
Backing logic for the Generator page's live demo: "Generate Data" -> "Run Detection".

Important design choice: this does NOT retrain any model. Retraining the GRU/classifier on
a button click would take minutes and is exactly the kind of fragile live-demo dependency
that breaks in front of judges. Instead:

  - "Generate Data" creates a small batch of new synthetic sessions (reusing the same
    injection logic as data_gen/generator.py, via a lightweight LiveEntity adapter over
    entities that already exist in Postgres) and inserts them as new rows.
  - "Run Detection" runs the ALREADY-TRAINED models (loaded once, cached) over just those
    new rows and appends the results to the alerts table.

Both steps are fast (seconds), which is what makes this safe to run live during judging.
"""
import json
import os
import sys
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from data_gen.generator import (  # noqa: E402
    AUTH_METHODS, OS_LIST, RESOURCE_POOL, fake, make_row, random_geo, random_mac,
)
from explain.reason_strings import risk_band  # noqa: E402
from explain.shap_layer import Explainer, compute_risk_score  # noqa: E402
from models.baseline_profile import (  # noqa: E402
    EntityProfiler, FeatureChannelScorer, IsolationForestBaseline,
)
from models.classifier import AnomalyClassifier  # noqa: E402
from models.features import FEATURE_COLUMNS, build_features, get_feature_matrix  # noqa: E402
from models.sequence_model import SequenceDetector  # noqa: E402

ATTACK_TYPES = [
    "brute_force", "impossible_travel", "credential_stuffing",
    "lateral_movement", "device_spoofing", "exfiltration",
]


class LiveEntity:
    """Minimal adapter exposing the same interface data_gen.generator's attack helpers
    expect from an Entity, populated from what's already in Postgres."""
    __slots__ = (
        "entity_id", "entity_type", "home_city", "home_country", "typical_resources",
        "login_hour_mean", "login_hour_std", "auth_method", "os", "mac", "protocol",
        "session_duration_mean", "cold_start", "drift",
    )

    def __init__(self, row, last_geo, last_fp):
        self.entity_id = row["entity_id"]
        self.entity_type = row["entity_type"]
        city_country = (last_geo or "Unknown, Unknown").split(", ", 1)
        self.home_city = city_country[0]
        self.home_country = city_country[1] if len(city_country) > 1 else "Unknown"
        try:
            self.typical_resources = list(json.loads(row["typical_resources"]))[:6] or [RESOURCE_POOL[0]]
        except Exception:
            self.typical_resources = [RESOURCE_POOL[0]]
        self.login_hour_mean = float(row["login_hour_mean"])
        self.login_hour_std = max(float(row["login_hour_std"]), 0.5)
        self.auth_method = np.random.choice(AUTH_METHODS)
        try:
            fp = json.loads(last_fp) if last_fp else {}
        except Exception:
            fp = {}
        self.os = fp.get("os", np.random.choice(OS_LIST))
        self.mac = fp.get("mac", random_mac())
        self.protocol = fp.get("protocol", "HTTPS")
        self.session_duration_mean = float(row["session_duration_mean"]) or 600.0
        self.cold_start = False
        self.drift = False

    def fingerprint(self, spoofed=False):
        if spoofed:
            return json.dumps({
                "os": np.random.choice([o for o in OS_LIST if o != self.os]),
                "mac": random_mac(),
                "protocol": self.protocol,
            })
        return json.dumps({"os": self.os, "mac": self.mac, "protocol": self.protocol})


@st.cache_resource(show_spinner=False)
def load_all_models():
    return {
        "profiler": EntityProfiler.load(),
        "iso": IsolationForestBaseline.load(),
        "chan": FeatureChannelScorer.load(),
        "seq_det": SequenceDetector.load(),
        "clf": AnomalyClassifier.load(),
    }


def get_live_entities(n=20):
    from dashboard.utils import run_query
    df = run_query("SELECT * FROM entity_profiles ORDER BY random() LIMIT :n", {"n": n})
    if df.empty:
        return []
    entities = []
    for _, row in df.iterrows():
        recent = run_query(
            "SELECT geo_location, device_fingerprint FROM raw_events "
            "WHERE entity_id = :eid ORDER BY timestamp DESC LIMIT 1",
            {"eid": row["entity_id"]},
        )
        last_geo = recent["geo_location"].iloc[0] if not recent.empty else None
        last_fp = recent["device_fingerprint"].iloc[0] if not recent.empty else None
        entities.append(LiveEntity(row, last_geo, last_fp))
    return entities


def _now_ts(offset_sec=0):
    return datetime.utcnow() + timedelta(seconds=offset_sec)


def generate_live_batch(entities, n_sessions=30, anomaly_pct=20):
    """Simple, controllable session generator for the demo: mostly normal traffic near
    'now', plus a judge-visible share of full-strength attacks cycling through all 6 types.
    """
    if not entities:
        return pd.DataFrame(), pd.Series(dtype=str)

    rows, labels = [], []
    n_anom = max(1, int(n_sessions * anomaly_pct / 100))
    n_normal = max(0, n_sessions - n_anom)
    t = 0

    for _ in range(n_normal):
        e = np.random.choice(entities)
        ts = _now_ts(t); t -= np.random.randint(5, 40)
        rows.append(make_row(e, ts)); labels.append("normal")

    for i in range(n_anom):
        attack = ATTACK_TYPES[i % len(ATTACK_TYPES)]
        e = np.random.choice(entities)
        ts = _now_ts(t); t -= np.random.randint(5, 40)

        if attack == "brute_force":
            attacker_ip = fake.ipv4_public()
            for k in range(np.random.randint(6, 12)):
                rows.append(make_row(e, ts + timedelta(seconds=k * 20), source_ip=attacker_ip,
                                     auth_success=False, duration=5))
                labels.append("brute_force")
        elif attack == "impossible_travel":
            rows.append(make_row(e, ts)); labels.append("normal")
            rows.append(make_row(e, ts + timedelta(minutes=10), geo=random_geo()))
            labels.append("impossible_travel")
        elif attack == "credential_stuffing":
            ip = fake.ipv4_public()
            targets = np.random.choice(entities, min(12, len(entities)), replace=False)
            for k, te in enumerate(targets):
                rows.append(make_row(te, ts + timedelta(seconds=k * 5), source_ip=ip,
                                     auth_success=np.random.rand() < 0.15, duration=5))
                labels.append("credential_stuffing")
        elif attack == "lateral_movement":
            unseen = [r for r in RESOURCE_POOL if r not in e.typical_resources]
            touched = list(np.random.choice(unseen, min(6, len(unseen)), replace=False))
            rows.append(make_row(e, ts, resource=", ".join(touched),
                                 command_sequence=[f"access:{r}" for r in touched],
                                 duration=np.random.uniform(300, 900)))
            labels.append("lateral_movement")
        elif attack == "device_spoofing":
            rows.append(make_row(e, ts, fingerprint=e.fingerprint(spoofed=True)))
            labels.append("device_spoofing")
        elif attack == "exfiltration":
            for k in range(np.random.randint(5, 8)):
                rows.append(make_row(e, (ts + timedelta(hours=k)).replace(hour=np.random.randint(0, 5)),
                                     resource=np.random.choice(e.typical_resources + ["backup_vault"]),
                                     duration=np.random.uniform(60, 300)))
                labels.append("exfiltration")

    df = pd.DataFrame(rows)
    df["label"] = labels
    return df, df.pop("label")


def insert_batch_to_db(df: pd.DataFrame, labels: pd.Series):
    from sqlalchemy import text
    from dashboard.utils import get_db_engine

    if df.empty:
        return []

    engine = get_db_engine()
    with engine.begin() as conn:
        max_id = conn.execute(text("SELECT COALESCE(MAX(event_id), 0) FROM raw_events")).scalar()

    df = df.copy()
    df["event_id"] = range(max_id + 1, max_id + 1 + len(df))
    df["split"] = "live"

    events_df = df.drop(columns=[])
    labels_df = pd.DataFrame({"event_id": df["event_id"], "label": labels.values})

    events_df.to_sql("raw_events", engine, if_exists="append", index=False, method="multi")
    labels_df.to_sql("ground_truth_labels", engine, if_exists="append", index=False, method="multi")
    with engine.begin() as conn:
        conn.execute(text(
            "SELECT setval(pg_get_serial_sequence('raw_events','event_id'), "
            "(SELECT MAX(event_id) FROM raw_events))"
        ))
    return df["event_id"].tolist()


def score_new_events(new_event_ids):
    """Fetch enough history for the involved entities to compute correct causal features,
    score just the new rows with the pre-trained models, and append to alerts."""
    from dashboard.utils import get_db_engine, run_query

    if not new_event_ids:
        return pd.DataFrame()

    ids_tuple = tuple(new_event_ids)
    new_rows = run_query(
        "SELECT entity_id FROM raw_events WHERE event_id = ANY(:ids)", {"ids": list(ids_tuple)}
    )
    entity_ids = new_rows["entity_id"].unique().tolist()

    history = run_query(
        "SELECT * FROM raw_events WHERE entity_id = ANY(:eids) ORDER BY timestamp",
        {"eids": entity_ids},
    )
    feat = build_features(history)
    scoring_rows = feat[feat["event_id"].isin(new_event_ids)].reset_index(drop=True)
    if scoring_rows.empty:
        return pd.DataFrame()

    models = load_all_models()
    seq_scores, seq_peaks, feat_errs = models["seq_det"].score(scoring_rows)
    dev = scoring_rows.apply(models["profiler"].deviation_score, axis=1)
    baseline_scores = np.array([d["combined"] for d in dev])
    iso_scores = models["iso"].score(scoring_rows)
    chan_raw, chan_which = models["chan"].score(scoring_rows)
    chan_pct = models["chan"].percentile_rank(chan_raw)

    X = get_feature_matrix(scoring_rows)
    pred_type, pred_conf = models["clf"].predict_with_confidence(X)

    seq_det = models["seq_det"]
    seq_pct = seq_det.percentile_rank(seq_scores, scoring_rows["entity_type"].values, "mean")
    peak_pct = seq_det.percentile_rank(seq_peaks, scoring_rows["entity_type"].values, "peak")
    risk = compute_risk_score(seq_pct, baseline_score=baseline_scores, iso_score=iso_scores,
                              seq_peak_percentile=peak_pct, channel_percentile=chan_pct)

    explainer = Explainer(models["clf"])
    pred_idx = [models["clf"].classes_.index(t) for t in pred_type]
    explanations = explainer.explain_batch(X, pred_idx, feat_errs)

    result = scoring_rows[["event_id", "entity_id", "entity_type"]].copy()
    result["anomaly_score"] = seq_scores
    result["predicted_type"] = pred_type
    result["risk_score"] = risk
    result["risk_band"] = [risk_band(r) for r in risk]
    result["reason"] = [e["reason"] for e in explanations]

    # Same component breakdown eval/run_pipeline.py persists, so alerts created from the
    # live demo get full detail on the Explain page too, instead of falling back to
    # "component scores aren't stored yet" the moment a judge clicks one.
    result["seq_percentile"] = seq_pct
    result["peak_percentile"] = peak_pct
    result["channel_percentile"] = chan_pct
    result["iso_score"] = iso_scores
    result["baseline_score"] = baseline_scores
    result["channel_z"] = chan_raw
    result["channel_top_feature"] = [FEATURE_COLUMNS[i] for i in chan_which]
    result["shap_top"] = [
        json.dumps([{"f": f, "s": round(v, 5)} for f, v in e["all_ranked"][:6]])
        for e in explanations
    ]

    engine = get_db_engine()
    db_cols = ["event_id", "entity_id", "anomaly_score", "predicted_type", "risk_score", "reason",
               "seq_percentile", "peak_percentile", "channel_percentile", "iso_score",
               "baseline_score", "channel_top_feature", "channel_z", "shap_top"]
    result[db_cols].to_sql("alerts", engine, if_exists="append", index=False, method="multi")

    from dashboard.utils import clear_all_caches
    clear_all_caches()
    return result


def reveal_ground_truth(event_ids):
    from dashboard.utils import run_query
    if not event_ids:
        return pd.DataFrame()
    return run_query(
        "SELECT event_id, label FROM ground_truth_labels WHERE event_id = ANY(:ids)",
        {"ids": list(event_ids)},
    )
