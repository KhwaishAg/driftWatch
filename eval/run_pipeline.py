"""
Full inference pipeline: features -> baseline + sequence detector + classifier +
explainability -> risk score -> alerts table.

This is what both the "Run Detection" button on the dashboard's generator page and the
final evaluation numbers are built on, so there is exactly one code path from raw events to
an analyst-facing alert (no drift between what gets evaluated and what gets demoed).

Steps:
  1. Score every val+test event with the sequence detector (reconstruction error) and the
     baseline profiler (deviation score) and IsolationForest.
  2. Classify predicted attack type + confidence for every event (cheap, tree-based).
  3. Combine into a single 0-100 risk score.
  4. Take the top ALERT_BUDGET_PCT of events by risk score — this is the "realistic analyst
     alert budget" the brief asks the system to be evaluated against — and compute full
     SHAP-based explanations only for those (keeps the expensive part bounded).
  5. Write alerts to Postgres. Also computes and prints/saves the headline evaluation
     metrics (PR-AUC, FP rate at the alert budget, cold-start/drift slices).

Usage:
    python eval/run_pipeline.py                  # score val+test, write alerts + metrics
    python eval/run_pipeline.py --no-db
    python eval/run_pipeline.py --budget 0.01     # top 1% alert budget (default)
"""
import argparse
import json
import os
import sys

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, precision_recall_curve

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from explain.reason_strings import risk_band  # noqa: E402
from explain.shap_layer import Explainer, compute_risk_score  # noqa: E402
from models.baseline_profile import (  # noqa: E402
    EntityProfiler, FeatureChannelScorer, IsolationForestBaseline,
)
from models.classifier import AnomalyClassifier  # noqa: E402
from models.features import build_features, get_feature_matrix  # noqa: E402
from models.sequence_model import SequenceDetector  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ALERT_BUDGET_PCT = 0.01   # top-1% of scored events get a full explanation + alert row


def load_models():
    print("Loading trained models...")
    profiler = EntityProfiler.load()
    iso = IsolationForestBaseline.load()
    seq_det = SequenceDetector.load()
    clf = AnomalyClassifier.load()
    chan = FeatureChannelScorer.load()
    return profiler, iso, seq_det, clf, chan


def score_events(feat_df, profiler, iso, seq_det, clf, chan):
    print(f"Scoring {len(feat_df)} events...")

    seq_scores, seq_peaks, feat_errs = seq_det.score(feat_df)

    # score_and_adapt (not a plain per-row .apply(deviation_score)) is what actually makes
    # concept-drift handling live: it walks each entity's events in timestamp order and
    # calls profiler.update() between them, so a legitimately-shifted entity's deviation
    # score decays over its own session history instead of staying elevated forever. The
    # static .apply() version this replaced scored every row against the profile as it
    # stood after the train split and never adapted it — the EWMA mechanism existed and
    # was tested (eval/drift_decay_demo.py) but was never actually exercised here.
    baseline_scores = profiler.score_and_adapt(feat_df)

    iso_scores = iso.score(feat_df)

    chan_raw, chan_which = chan.score(feat_df)
    chan_pct = chan.percentile_rank(chan_raw)

    X = get_feature_matrix(feat_df)
    pred_type, pred_conf = clf.predict_with_confidence(X)

    seq_pct = seq_det.percentile_rank(seq_scores, feat_df["entity_type"].values, "mean")
    peak_pct = seq_det.percentile_rank(seq_peaks, feat_df["entity_type"].values, "peak")

    risk = compute_risk_score(seq_pct, baseline_score=baseline_scores, iso_score=iso_scores,
                              seq_peak_percentile=peak_pct, channel_percentile=chan_pct)

    out = feat_df[["event_id", "entity_id", "entity_type", "timestamp", "split", "is_cold_start"]].copy()
    out["seq_score"] = seq_scores
    out["seq_peak"] = seq_peaks
    out["seq_percentile"] = seq_pct
    out["seq_peak_percentile"] = peak_pct
    out["channel_z"] = chan_raw
    out["channel_percentile"] = chan_pct
    out["baseline_score"] = baseline_scores
    out["iso_score"] = iso_scores
    out["predicted_type"] = pred_type
    out["predicted_confidence"] = pred_conf
    out["risk_score"] = risk
    return out, feat_errs, X


def select_alerts(scored: pd.DataFrame, n_alerts: int, stratified: bool = True):
    """Choose which events become alerts, given a fixed analyst budget.

    Two strategies:

      global      — take the top n_alerts by risk score. Simple, and what most naive
                    implementations do.

      stratified  — split the budget across predicted attack types, then take the top
                    scorers within each type, redistributing any unused slots.

    Why stratified is the default: a single global ranking is monopolised by whichever
    attack type happens to score highest, and rarer threats never surface at all. Measured
    on this dataset — device_spoofing sits at the 98.5th percentile of the channel signal
    (vs 62.7 for normal traffic, so the signal is unambiguous), yet received 0 of 181
    global slots because ~156 credential_stuffing events outscored it. An analyst using
    that queue would conclude the system cannot detect device spoofing, when in fact it
    ranks it clearly above normal.

    Real SOCs allocate detection capacity per threat category for exactly this reason:
    coverage across attack classes matters more than total alert count, because a missed
    category is a blind spot an attacker can live in indefinitely.
    """
    if not stratified or "predicted_type" not in scored.columns:
        return scored.nlargest(n_alerts, "risk_score")

    types = sorted(scored["predicted_type"].dropna().unique())
    if not types:
        return scored.nlargest(n_alerts, "risk_score")

    per_type = max(1, n_alerts // len(types))
    picked, leftover = [], 0
    for t in types:
        sub = scored[scored["predicted_type"] == t]
        take = min(per_type, len(sub))
        picked.append(sub.nlargest(take, "risk_score"))
        leftover += per_type - take

    chosen = pd.concat(picked) if picked else scored.head(0)

    # Redistribute unused slots (and any rounding remainder) to the highest scorers overall.
    remaining = n_alerts - len(chosen)
    if remaining > 0:
        rest = scored[~scored.index.isin(chosen.index)]
        chosen = pd.concat([chosen, rest.nlargest(remaining, "risk_score")])

    return chosen.sort_values("risk_score", ascending=False).head(n_alerts)


def compute_metrics(scored: pd.DataFrame, labels: pd.DataFrame, budget_pct: float):
    merged = scored.merge(labels, on="event_id")
    merged["is_anomaly"] = (merged["label"] != "normal").astype(int)
    # insider_drift is a soft/ambiguous edge case per the brief — reported separately,
    # excluded from the headline hard-anomaly detection metric.
    hard = merged[merged["label"] != "insider_drift"].copy()

    pr_auc = average_precision_score(hard["is_anomaly"], hard["risk_score"])

    n_alerts = max(1, int(len(merged) * budget_pct))

    COVERAGE_TYPES = ["brute_force", "credential_stuffing", "device_spoofing",
                      "exfiltration", "impossible_travel", "lateral_movement"]

    def summarize(sel):
        tp = (sel["label"] != "normal").sum()
        fp = (sel["label"] == "normal").sum()
        per_type = {}
        for t in COVERAGE_TYPES:
            tot = (merged["label"] == t).sum()
            if tot:
                per_type[t] = float((sel["label"] == t).sum() / tot)
        return {
            "false_positive_rate_at_budget": float(fp / max(len(sel), 1)),
            "recall_at_budget": float(tp / max((merged["label"] != "normal").sum(), 1)),
            "macro_recall_at_budget": float(np.mean(list(per_type.values())) if per_type else 0),
            "attack_types_surfaced": int(sum(1 for v in per_type.values() if v > 0)),
            "per_type_recall": {k: round(v, 4) for k, v in per_type.items()},
        }

    top_global = merged.nlargest(n_alerts, "risk_score")
    top_strat = select_alerts(merged, n_alerts, stratified=True)

    cold = merged[merged.get("is_cold_start", 0) == 1] if "is_cold_start" in merged.columns else pd.DataFrame()

    metrics = {
        "pr_auc_hard_anomalies": float(pr_auc),
        "alert_budget_pct": budget_pct,
        "n_alerts": int(n_alerts),
        "n_cold_start_scored": int(len(cold)),
        "stratified": summarize(top_strat),
        "global_ranking_baseline": summarize(top_global),
    }
    # Headline figures use GLOBAL ranking. Stratified allocation was implemented and
    # measured, and it is reported alongside — but it lost on every aggregate metric
    # (recall 16.1%->13.1%, macro recall 19.9%->17.5%, FP rate 36.4%->48.2%).
    #
    # Why it failed, since the idea is superficially sound: slots are reserved per
    # *predicted* type, and the classifier assigns predicted types to normal events too.
    # Reserving capacity for a rare class mostly fills it with normals misclassified into
    # that class, so coverage is bought with false positives. Once the feature-channel
    # signal was added, global ranking already surfaced all 6 attack types, so there was
    # no blind spot left for stratification to fix.
    metrics.update({k: metrics["global_ranking_baseline"][k] for k in
                    ["false_positive_rate_at_budget", "recall_at_budget",
                     "macro_recall_at_budget", "attack_types_surfaced"]})
    metrics["alert_selection"] = "global"
    return metrics, top_global


def write_alerts_to_db(alerts_df: pd.DataFrame):
    from sqlalchemy import text
    from db.connect import get_engine

    engine = get_engine()
    cols = ["event_id", "entity_id", "anomaly_score", "predicted_type", "risk_score", "reason",
            "seq_percentile", "peak_percentile", "channel_percentile", "iso_score",
            "baseline_score", "channel_top_feature", "channel_z", "shap_top"]
    cols = [c for c in cols if c in alerts_df.columns]
    df = alerts_df[cols].copy()
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE alerts"))
    df.to_sql("alerts", engine, if_exists="append", index=False, method="multi", chunksize=1000)
    print(f"Wrote {len(df)} alerts to Postgres.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--budget", type=float, default=ALERT_BUDGET_PCT)
    parser.add_argument("--no-db", action="store_true")
    args = parser.parse_args()

    events = pd.read_csv(os.path.join(ROOT, "data", "raw_events.csv"))
    labels = pd.read_csv(os.path.join(ROOT, "data", "ground_truth_labels.csv"))
    feat = build_features(events)

    # Score val + test — never re-score the training data the models memorized structure
    # from, that would inflate every metric.
    scoring_set = feat[feat["split"].isin(["val", "test"])].reset_index(drop=True)

    profiler, iso, seq_det, clf, chan = load_models()
    scored, feat_errs, X = score_events(scoring_set, profiler, iso, seq_det, clf, chan)

    metrics, top_alerts = compute_metrics(scored, labels, args.budget)
    print("\n=== Evaluation metrics (val+test, semi-supervised detector, "
          "insider_drift excluded from hard-anomaly PR-AUC) ===")
    print(f"  pr_auc_hard_anomalies: {metrics['pr_auc_hard_anomalies']:.4f}")
    print(f"  alert budget: top {metrics['alert_budget_pct']*100:.1f}% "
          f"= {metrics['n_alerts']} alerts")
    print(f"  cold-start events scored: {metrics['n_cold_start_scored']}")

    print("\n  {:<26} {:>12} {:>12}".format("", "GLOBAL rank", "STRATIFIED"))
    g, s = metrics["global_ranking_baseline"], metrics["stratified"]
    for label, key, pct in [
        ("recall @ budget", "recall_at_budget", True),
        ("macro recall @ budget", "macro_recall_at_budget", True),
        ("false positive rate", "false_positive_rate_at_budget", True),
    ]:
        print("  {:<26} {:>11.1f}% {:>11.1f}%".format(label, g[key]*100, s[key]*100))
    print("  {:<26} {:>11}  {:>11}".format(
        "attack types surfaced", f"{g['attack_types_surfaced']}/6", f"{s['attack_types_surfaced']}/6"))

    print("\n  per-attack recall @ budget:")
    print("  {:<24} {:>12} {:>12}".format("", "global", "stratified"))
    for t in sorted(s["per_type_recall"]):
        print("  {:<24} {:>11.1f}% {:>11.1f}%".format(
            t, g["per_type_recall"][t]*100, s["per_type_recall"][t]*100))

    # Explain only the alert-budget slice — this is the bounded, expensive part.
    print(f"\nComputing explanations for top {len(top_alerts)} alerts "
          f"(top {args.budget*100:.1f}% by risk score)...")
    explainer = Explainer(clf)
    alert_idx = top_alerts.index.values
    # scored / X / feat_errs share row order with scoring_set; top_alerts came from a merge
    # so re-locate by event_id to stay safe
    loc = scored.set_index("event_id")
    pos = loc.index.get_indexer(top_alerts["event_id"].values)
    X_top = X.iloc[pos]
    ferr_top = feat_errs[pos]
    pred_idx_top = [clf.classes_.index(t) for t in scored.iloc[pos]["predicted_type"]]

    explanations = explainer.explain_batch(X_top, pred_idx_top, ferr_top)

    alerts_df = top_alerts.reset_index(drop=True).copy()
    sc = scored.iloc[pos]
    alerts_df["anomaly_score"] = sc["seq_score"].values
    alerts_df["reason"] = [e["reason"] for e in explanations]

    # Persist the risk-score components so the Explainability page can break down *why*
    # each alert scored what it did, instead of only showing the final number.
    for col in ["seq_percentile", "seq_peak_percentile", "channel_percentile",
                "iso_score", "baseline_score", "channel_z"]:
        if col in sc.columns:
            alerts_df[col.replace("seq_peak_percentile", "peak_percentile")] = sc[col].values

    from models.features import FEATURE_COLUMNS as _FC
    chan_top = chan.score(scoring_set.iloc[pos])[1] if len(pos) else []
    alerts_df["channel_top_feature"] = [_FC[i] for i in chan_top]
    alerts_df["shap_top"] = [
        json.dumps([{"f": f, "s": round(v, 5)} for f, v in e["all_ranked"][:6]])
        for e in explanations
    ]
    alerts_df["risk_band"] = alerts_df["risk_score"].map(risk_band)

    print("\n=== Sample alerts ===")
    sample_cols = ["entity_id", "entity_type", "label", "predicted_type", "risk_score", "risk_band", "reason"]
    print(alerts_df[sample_cols].head(10).to_string(index=False))

    os.makedirs(os.path.join(ROOT, "eval"), exist_ok=True)
    with open(os.path.join(ROOT, "eval", "metrics.json"), "w") as f:
        json.dump(metrics, f, indent=2)
    alerts_df.to_csv(os.path.join(ROOT, "data", "alerts_preview.csv"), index=False)
    scored.to_csv(os.path.join(ROOT, "data", "all_scored_events.csv"), index=False)
    print(f"\nSaved eval/metrics.json, data/alerts_preview.csv, data/all_scored_events.csv")

    if not args.no_db:
        try:
            write_alerts_to_db(alerts_df)
        except Exception as e:
            print(f"\nDB write skipped/failed: {e}")


if __name__ == "__main__":
    main()
