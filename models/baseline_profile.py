"""
Deliverable 2 — Baseline profiling model.

Two complementary pieces:

1. `EntityProfiler` — per-entity statistical "normal" representation (login hours, typical
   geos/resources, session duration, auth failure rate). Uses an exponentially-weighted
   update so that old behavior decays and legitimate evolution is absorbed rather than
   permanently flagged. This is the concept-drift mechanism.

   Cold-start: entities with fewer than COLD_START_THRESHOLD observed sessions fall back to
   an entity-type-level population prior instead of being unscorable.

2. `IsolationForestBaseline` — a non-sequential tabular anomaly score per entity_type,
   trained on the engineered features. Serves as a fast secondary signal and a fallback if
   the sequence model underperforms.

Usage:
    python models/baseline_profile.py            # fit on train split, write profiles to Postgres
    python models/baseline_profile.py --no-db    # local only
"""
import argparse
import json
import os
import pickle
import sys

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from models.features import (  # noqa: E402
    COLD_START_THRESHOLD,
    FEATURE_COLUMNS,
    build_features,
    get_feature_matrix,
)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAVED_DIR = os.path.join(ROOT, "models", "saved")

# Exponential decay factor for rolling profile updates. Lower = faster adaptation to drift.
EWMA_ALPHA = 0.15


class EntityProfiler:
    """Per-entity behavioral profile with EWMA updates (concept-drift handling) and
    entity-type priors (cold-start handling)."""

    def __init__(self, alpha: float = EWMA_ALPHA):
        self.alpha = alpha
        self.profiles = {}       # entity_id -> dict of stats
        self.type_priors = {}    # entity_type -> dict of population-level stats

    # -- fitting ------------------------------------------------------------
    def fit(self, df: pd.DataFrame):
        """Build profiles from a (normal-only, ideally) training frame."""
        self._fit_type_priors(df)
        for entity_id, g in df.groupby("entity_id", sort=False):
            self.profiles[entity_id] = self._summarize(g)
        return self

    def _fit_type_priors(self, df):
        for etype, g in df.groupby("entity_type", sort=False):
            self.type_priors[etype] = self._summarize(g, is_prior=True)

    def _summarize(self, g: pd.DataFrame, is_prior: bool = False) -> dict:
        hours = g["hour_of_day"].values
        # circular-safe-ish hour stats: for a hackathon-scale simplification we use linear
        # mean/std but record the modal hour bucket too, which is robust to wraparound.
        return {
            "entity_type": g["entity_type"].iloc[0] if not is_prior else None,
            "login_hour_mean": float(np.mean(hours)) if len(hours) else 12.0,
            "login_hour_std": float(np.std(hours)) if len(hours) > 1 else 4.0,
            "typical_geos": list(pd.Series(g["geo_location"]).value_counts().head(5).index),
            "typical_resources": sorted({
                r.strip()
                for row in g["resource_accessed"].fillna("").astype(str)
                for r in row.split(",") if r.strip()
            }),
            "session_duration_mean": float(g["session_duration_sec"].mean()),
            "session_duration_std": float(g["session_duration_sec"].std() or 1.0),
            "auth_failure_rate": float(g["auth_failed"].mean()),
            "n_sessions_seen": int(len(g)),
        }

    # -- drift-aware update -------------------------------------------------
    def update(self, entity_id: str, event: pd.Series):
        """EWMA update of a single entity's profile with one new (assumed-benign) event.

        This is what prevents permanent flagging under concept drift: as an entity's
        legitimate behavior shifts, the profile follows it with a controlled lag.
        """
        p = self.profiles.get(entity_id)
        if p is None:
            p = dict(self.type_priors.get(event["entity_type"], self._empty_prior()))
            p["n_sessions_seen"] = 0
            self.profiles[entity_id] = p
        a = self.alpha
        p["login_hour_mean"] = (1 - a) * p["login_hour_mean"] + a * event["hour_of_day"]
        p["session_duration_mean"] = (
            (1 - a) * p["session_duration_mean"] + a * event["session_duration_sec"]
        )
        p["auth_failure_rate"] = (1 - a) * p["auth_failure_rate"] + a * event["auth_failed"]
        geo = event.get("geo_location")
        if geo and geo not in p["typical_geos"]:
            p["typical_geos"] = ([geo] + list(p["typical_geos"]))[:5]
        p["n_sessions_seen"] += 1

    @staticmethod
    def _empty_prior():
        return {
            "entity_type": None, "login_hour_mean": 12.0, "login_hour_std": 4.0,
            "typical_geos": [], "typical_resources": [], "session_duration_mean": 600.0,
            "session_duration_std": 300.0, "auth_failure_rate": 0.0, "n_sessions_seen": 0,
        }

    # -- scoring ------------------------------------------------------------
    def get_profile(self, entity_id: str, entity_type: str = None):
        """Return (profile, is_cold_start). Falls back to the entity-type prior when the
        entity is unknown or has too little history."""
        p = self.profiles.get(entity_id)
        if p is None or p["n_sessions_seen"] < COLD_START_THRESHOLD:
            prior = self.type_priors.get(entity_type) or self._empty_prior()
            if p is None:
                return prior, True
            # blend sparse entity history with the population prior, weighted by evidence
            w = p["n_sessions_seen"] / COLD_START_THRESHOLD
            blended = dict(prior)
            for k in ("login_hour_mean", "session_duration_mean", "auth_failure_rate"):
                blended[k] = w * p[k] + (1 - w) * prior[k]
            blended["typical_geos"] = p["typical_geos"] or prior["typical_geos"]
            blended["typical_resources"] = p["typical_resources"] or prior["typical_resources"]
            blended["n_sessions_seen"] = p["n_sessions_seen"]
            return blended, True
        return p, False

    def deviation_score(self, event: pd.Series) -> dict:
        """Interpretable per-event deviation from the entity's profile.

        Returns individual components (used later for explanation strings) plus a
        combined 0-1 score.
        """
        p, cold = self.get_profile(event["entity_id"], event.get("entity_type"))
        hour_dev = abs(event["hour_of_day"] - p["login_hour_mean"])
        hour_dev = min(hour_dev, 24 - hour_dev) / 12.0  # circular, normalized 0-1
        dur_dev = abs(event["session_duration_sec"] - p["session_duration_mean"]) / max(
            p["session_duration_std"], 1.0
        )
        dur_dev = float(np.clip(dur_dev / 5.0, 0, 1))
        geo_dev = 0.0 if event.get("geo_location") in p["typical_geos"] else 1.0
        resources = [r.strip() for r in str(event.get("resource_accessed", "")).split(",") if r.strip()]
        if resources and p["typical_resources"]:
            novel = sum(1 for r in resources if r not in p["typical_resources"])
            res_dev = novel / len(resources)
        else:
            res_dev = 0.0
        fail_dev = float(min(1.0, event.get("entity_failure_rate_24h", 0) / max(p["auth_failure_rate"], 0.05)))
        fail_dev = fail_dev if event.get("auth_failed", 0) else 0.0

        # Device-identity deviation. Added after measuring that device_spoofing had 0/191
        # recall at the top-1% alert budget: the profiler was ignoring device_fingerprint
        # entirely, so the single most diagnostic signal for that attack never reached the
        # risk score from this component.
        fp_dev = float(event.get("fingerprint_mismatch", 0) or 0)

        # Geo novelty is already computed causally in the feature layer; reuse it so a
        # first-ever location contributes even when typical_geos is sparse.
        geo_dev = max(geo_dev, float(event.get("is_new_geo", 0) or 0))

        components = {
            "hour": hour_dev, "duration": dur_dev, "geo": geo_dev,
            "resource": res_dev, "auth_failure": fail_dev, "fingerprint": fp_dev,
        }
        # max() alongside mean(): a single unambiguous signal (spoofed fingerprint) should
        # not be averaged away by five quiet ones. Weighted 70/30 toward the mean so the
        # component stays a broad summary rather than a max-detector.
        vals = [hour_dev, dur_dev, geo_dev, res_dev, fail_dev, fp_dev]
        combined = float(0.7 * np.mean(vals) + 0.3 * np.max(vals))
        # Cold-start entities get a mild uncertainty bump rather than a free pass or an
        # automatic alert — documented design choice.
        if cold:
            combined = min(1.0, combined * 1.15)
        components["is_cold_start"] = float(cold)
        components["combined"] = combined
        return components

    # -- drift-adaptive scoring -----------------------------------------------
    def score_and_adapt(self, feat_df: pd.DataFrame) -> np.ndarray:
        """Score every row against its entity's CURRENT profile, then adapt that profile
        with the event before moving to the entity's next event in time.

        This is what actually turns on concept-drift handling. Until this method existed,
        every caller scored with feat_df.apply(self.deviation_score, axis=1) — which calls
        deviation_score() per row but never update(), so the profile fit once on the train
        split stayed frozen through the whole of val/test. update() was real, tested code
        (see score_and_adapt's caller history / eval/drift_decay_demo.py) that nothing in
        the pipeline actually invoked. This method processes each entity's rows in
        timestamp order and calls update() between them, so a legitimately-shifted entity's
        deviation score decays over its own session history instead of staying elevated
        forever, matching what the report/deck describe.

        Each score is computed BEFORE that row's update — an event is judged against what
        the profile knew up to that point, never against a profile that has already
        absorbed it, which would leak the "future" into its own score.

        Carried-over, pre-existing limitation: update() has no attack-awareness and assumes
        the event it's given is benign (see update()'s docstring) — that assumption existed
        as soon as update() was written, and is simply now actually exercised rather than
        dormant. A successful slow/low attack could in principle be partially absorbed as
        "normal" here; this is a documented tradeoff of EWMA baselines generally, not
        something this method introduces.
        """
        if "timestamp" not in feat_df.columns or "entity_id" not in feat_df.columns:
            raise ValueError("score_and_adapt needs entity_id + timestamp to order events causally")

        scores = np.empty(len(feat_df))
        order = pd.DataFrame({
            "pos": np.arange(len(feat_df)),
            "entity_id": feat_df["entity_id"].values,
            "ts": pd.to_datetime(feat_df["timestamp"]).values,
        }).sort_values(["entity_id", "ts"], kind="stable")

        for _, group in order.groupby("entity_id", sort=False):
            for pos in group["pos"].values:
                event = feat_df.iloc[pos]
                scores[pos] = self.deviation_score(event)["combined"]
                self.update(event["entity_id"], event)
        return scores

    # -- persistence --------------------------------------------------------
    def save(self, path=None):
        path = path or os.path.join(SAVED_DIR, "entity_profiler.pkl")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            pickle.dump({"profiles": self.profiles, "type_priors": self.type_priors,
                         "alpha": self.alpha}, f)
        return path

    @classmethod
    def load(cls, path=None):
        path = path or os.path.join(SAVED_DIR, "entity_profiler.pkl")
        with open(path, "rb") as f:
            state = pickle.load(f)
        obj = cls(alpha=state.get("alpha", EWMA_ALPHA))
        obj.profiles = state["profiles"]
        obj.type_priors = state["type_priors"]
        return obj


class FeatureChannelScorer:
    """Max standardized per-feature deviation, computed directly from the feature vector.

    Why this exists as a separate signal from the GRU's reconstruction error:

    A reconstruction error — mean OR peak — is a summary over 19 features. A rare binary
    feature that fires on 0.4% of normal traffic (device fingerprint change) carries
    enormous information when it fires, but contributes at most 1/19th of a reconstruction
    summary, and the autoencoder partially learns to reproduce it anyway. Measured
    consequence: device_spoofing sat at 0/99 recall at the top-1% budget even after the
    peak-error term was added and weighted at 0.7, because its raw peak still only mapped
    to the 98th percentile of normal (whose own tail reaches p99=85, p100=143) — roughly
    350 normal events outranked the typical spoofing event, against a budget of 181.

    Standardizing each feature independently against the normal distribution for that
    entity_type fixes the scale problem: a feature with p=0.004 base rate yields |z| ~ 15
    when it fires, which no averaging can suppress. Taking the max over channels means
    "one thing is extremely wrong" is scored on its own terms rather than diluted.

    Robust statistics (median / MAD) are used because several features are heavily skewed
    (geo_velocity_kmh, ip_entity_fanout_1h), where mean/std would be dominated by outliers.
    """

    def __init__(self, clip_z: float = 20.0):
        self.clip_z = clip_z
        self.stats = {}   # entity_type -> (median[], scale[])

    def fit(self, feat_df: pd.DataFrame):
        for etype, g in feat_df.groupby("entity_type", sort=False):
            X = get_feature_matrix(g).values
            med = np.median(X, axis=0)
            mad = np.median(np.abs(X - med), axis=0) * 1.4826   # -> comparable to std
            # Fall back to std where MAD collapses (constant or near-binary features), then
            # to 1.0, so a rare binary feature keeps a small scale and a large z when set.
            std = X.std(axis=0)
            scale = np.where(mad > 1e-6, mad, np.where(std > 1e-6, std, 1.0))
            self.stats[etype] = (med, scale)
        return self

    def score(self, feat_df: pd.DataFrame):
        """Returns (max_z_per_event, argmax_feature_index_per_event).

        Grouped by boolean mask on .values, not by g.index from groupby — feat_df's pandas
        index labels are not guaranteed to be a contiguous 0..len-1 range (e.g. a caller
        passing scoring_set.iloc[pos] keeps the parent frame's original labels), and X_all
        below is always positional. Indexing X_all/out/which with g.index directly assumes
        those labels ARE positions, which silently corrupts results (or raises IndexError,
        as it did here once a caller finally passed a non-contiguous slice) whenever that
        assumption doesn't hold. Boolean masks on the underlying numpy array sidestep the
        label/position distinction entirely.
        """
        X_all = get_feature_matrix(feat_df).values
        n = len(feat_df)
        out = np.zeros(n)
        which = np.zeros(n, dtype=int)
        etypes = feat_df["entity_type"].values
        for etype in pd.unique(etypes):
            mask = etypes == etype
            stats = self.stats.get(etype)
            if stats is None:
                stats = next(iter(self.stats.values()))
            med, scale = stats
            z = np.abs(X_all[mask] - med) / scale
            z = np.clip(z, 0, self.clip_z)
            out[mask] = z.max(axis=1)
            which[mask] = z.argmax(axis=1)
        return out, which

    def percentile_rank(self, scores, reference=None):
        """Map max-z to 0-100 against the normal training distribution of max-z."""
        ref = self.reference_ if reference is None else reference
        return np.interp(scores, ref, np.linspace(0, 100, 101), left=0, right=100)

    def fit_reference(self, feat_df: pd.DataFrame):
        s, _ = self.score(feat_df)
        self.reference_ = np.percentile(s, np.linspace(0, 100, 101))
        return self

    def save(self, path=None):
        path = path or os.path.join(SAVED_DIR, "channel_scorer.pkl")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            pickle.dump({"stats": self.stats, "clip_z": self.clip_z,
                         "reference": getattr(self, "reference_", None)}, f)
        return path

    @classmethod
    def load(cls, path=None):
        path = path or os.path.join(SAVED_DIR, "channel_scorer.pkl")
        with open(path, "rb") as f:
            s = pickle.load(f)
        obj = cls(clip_z=s.get("clip_z", 20.0))
        obj.stats = s["stats"]
        obj.reference_ = s.get("reference")
        return obj


class IsolationForestBaseline:
    """Per-entity-type IsolationForest on engineered features. Secondary tabular signal."""

    def __init__(self, contamination=0.03, random_state=42):
        self.contamination = contamination
        self.random_state = random_state
        self.models = {}   # entity_type -> (scaler, model)

    def fit(self, feat_df: pd.DataFrame):
        for etype, g in feat_df.groupby("entity_type", sort=False):
            X = get_feature_matrix(g)
            scaler = StandardScaler().fit(X)
            model = IsolationForest(
                n_estimators=150, contamination=self.contamination,
                random_state=self.random_state, n_jobs=-1,
            ).fit(scaler.transform(X))
            self.models[etype] = (scaler, model)
        return self

    def score(self, feat_df: pd.DataFrame) -> np.ndarray:
        """Higher = more anomalous, normalized to roughly 0-1."""
        out = np.zeros(len(feat_df))
        # Boolean mask on .values, not g.index — see FeatureChannelScorer.score for why
        # label-based indexing here breaks the moment feat_df isn't a fresh 0..len-1 frame.
        etypes = feat_df["entity_type"].values
        for etype in pd.unique(etypes):
            if etype not in self.models:
                continue
            mask = etypes == etype
            scaler, model = self.models[etype]
            raw = -model.score_samples(scaler.transform(get_feature_matrix(feat_df[mask])))
            out[mask] = raw
        # min-max normalize across the batch for comparability
        rng = out.max() - out.min()
        return (out - out.min()) / rng if rng > 0 else out

    def save(self, path=None):
        path = path or os.path.join(SAVED_DIR, "isolation_forest.pkl")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            pickle.dump(self.models, f)
        return path

    @classmethod
    def load(cls, path=None):
        path = path or os.path.join(SAVED_DIR, "isolation_forest.pkl")
        obj = cls()
        with open(path, "rb") as f:
            obj.models = pickle.load(f)
        return obj


# ---------------------------------------------------------------------------
# Persistence to Postgres
# ---------------------------------------------------------------------------

def write_profiles_to_db(profiler: EntityProfiler):
    from sqlalchemy import text
    from db.connect import get_engine

    rows = []
    for entity_id, p in profiler.profiles.items():
        rows.append({
            "entity_id": entity_id,
            "entity_type": p.get("entity_type") or "user",
            "login_hour_mean": p["login_hour_mean"],
            "login_hour_std": p["login_hour_std"],
            "typical_geos": json.dumps(p["typical_geos"]),
            "typical_resources": json.dumps(p["typical_resources"]),
            "session_duration_mean": p["session_duration_mean"],
            "session_duration_std": p["session_duration_std"],
            "auth_failure_rate": p["auth_failure_rate"],
            "n_sessions_seen": p["n_sessions_seen"],
        })
    df = pd.DataFrame(rows)
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE entity_profiles"))
    df.to_sql("entity_profiles", engine, if_exists="append", index=False,
              method="multi", chunksize=1000)
    print(f"Wrote {len(df)} entity profiles to Postgres.")


# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-db", action="store_true")
    args = parser.parse_args()

    events = pd.read_csv(os.path.join(ROOT, "data", "raw_events.csv"))
    labels = pd.read_csv(os.path.join(ROOT, "data", "ground_truth_labels.csv"))

    print(f"Building features for {len(events)} events...")
    feat = build_features(events).merge(labels, on="event_id")

    train = feat[feat["split"] == "train"].reset_index(drop=True)
    # Profiles are built from normal training behavior only — this is the semi-supervised
    # setup that sidesteps the class-imbalance problem.
    train_normal = train[train["label"] == "normal"].reset_index(drop=True)
    print(f"Train rows: {len(train)} (normal only: {len(train_normal)})")

    profiler = EntityProfiler().fit(train_normal)
    print(f"Built profiles for {len(profiler.profiles)} entities, "
          f"{len(profiler.type_priors)} entity-type priors.")
    p = profiler.save()
    print(f"Saved profiler -> {p}")

    iso = IsolationForestBaseline().fit(train_normal)
    p = iso.save()
    print(f"Saved IsolationForest ({len(iso.models)} per-type models) -> {p}")

    chan = FeatureChannelScorer().fit(train_normal).fit_reference(train_normal)
    p = chan.save()
    print(f"Saved FeatureChannelScorer ({len(chan.stats)} per-type stat sets) -> {p}")

    # Quick quality check on the held-out test split
    test = feat[feat["split"] == "test"].reset_index(drop=True)
    dev_scores = test.apply(profiler.deviation_score, axis=1)
    test["baseline_score"] = [d["combined"] for d in dev_scores]
    test["iso_score"] = iso.score(test)
    chan_raw, chan_which = chan.score(test)
    test["channel_z"] = chan_raw
    test["channel_pct"] = chan.percentile_rank(chan_raw)
    test["channel_feature"] = [FEATURE_COLUMNS[i] for i in chan_which]

    print("\nMean baseline deviation score by label (test split):")
    print(test.groupby("label")[["baseline_score", "iso_score", "channel_z", "channel_pct"]]
              .mean().round(3).to_string())

    print("\nDominant deviating feature per label (what the channel scorer keys on):")
    for lab, g in test.groupby("label"):
        top = g["channel_feature"].value_counts().head(2)
        print(f"  {lab:22s} " + ", ".join(f"{k}={v}" for k, v in top.items()))

    cold = test[test["is_cold_start"] == 1]
    print(f"\nCold-start events in test: {len(cold)} "
          f"({len(cold)/max(len(test),1)*100:.1f}%) — scored via type prior, not skipped.")

    os.makedirs(os.path.join(ROOT, "data"), exist_ok=True)
    test[["event_id", "baseline_score", "iso_score", "channel_z", "channel_pct"]].to_csv(
        os.path.join(ROOT, "data", "baseline_scores_test.csv"), index=False)

    if not args.no_db:
        try:
            write_profiles_to_db(profiler)
        except Exception as e:
            print(f"\nDB write skipped/failed: {e}")


if __name__ == "__main__":
    main()
