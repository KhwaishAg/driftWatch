"""
Tune the risk-fusion weights on the VALIDATION split.

Discipline note: the search runs against `val` only, and the winning weights are then
evaluated once on `test`. Selecting weights on the test split would inflate every headline
number in the report, which is exactly the mistake this file exists to avoid.

Usage:
    python eval/tune_fusion.py                 # sweep + report best weights
    python eval/tune_fusion.py --apply         # also write the winner into explain/shap_layer.py
"""
import argparse
import itertools
import json
import os
import sys

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from explain.shap_layer import compute_risk_score  # noqa: E402
from models.baseline_profile import (  # noqa: E402
    EntityProfiler, FeatureChannelScorer, IsolationForestBaseline,
)
from models.features import build_features, get_feature_matrix  # noqa: E402
from models.sequence_model import SequenceDetector  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUDGET = 0.01


# Attack types the system is expected to cover. insider_drift is excluded — the brief
# defines it as a deliberately ambiguous edge case for false-positive tuning, so rewarding
# the optimizer for surfacing it would be optimizing for the wrong thing.
COVERAGE_TYPES = [
    "brute_force", "credential_stuffing", "device_spoofing",
    "exfiltration", "impossible_travel", "lateral_movement",
]


def evaluate(risk, labels, budget=BUDGET):
    """PR-AUC + recall/FP at the alert budget + MACRO recall across attack types.

    macro_recall is the selection objective. Global PR-AUC is dominated by whichever
    attack types happen to be most frequent (here: 238 insider_drift, 156
    credential_stuffing), so optimising it rewards ignoring rarer classes entirely —
    measured consequence: the first sweep chose a peak weight of 0.1 and left
    device_spoofing at 0/99 recall despite its peak signal being 10.7x the normal level.
    Macro recall weights every attack type equally, which matches what a SOC actually
    needs: coverage, not raw alert count.
    """
    is_anom = (labels != "normal").values
    hard_mask = (labels != "insider_drift").values
    pr_auc = average_precision_score(is_anom[hard_mask], risk[hard_mask])

    n_alerts = max(1, int(len(risk) * budget))
    top_idx = np.argsort(-risk)[:n_alerts]
    top_set = set(top_idx.tolist())
    tp = is_anom[top_idx].sum()

    per_type = {}
    for lab in COVERAGE_TYPES:
        idxs = np.where((labels == lab).values)[0]
        if len(idxs) == 0:
            continue
        per_type[lab] = sum(1 for i in idxs if i in top_set) / len(idxs)

    return {
        "pr_auc": float(pr_auc),
        "recall_at_budget": float(tp / max(is_anom.sum(), 1)),
        "macro_recall": float(np.mean(list(per_type.values())) if per_type else 0.0),
        "types_covered": int(sum(1 for v in per_type.values() if v > 0)),
        "fp_rate_at_budget": float(1 - tp / n_alerts),
        "n_alerts": int(n_alerts),
    }


def per_type_recall(risk, labels, budget=BUDGET):
    n_alerts = max(1, int(len(risk) * budget))
    top_idx = set(np.argsort(-risk)[:n_alerts].tolist())
    out = {}
    for lab in sorted(set(labels) - {"normal"}):
        idxs = np.where((labels == lab).values)[0]
        got = sum(1 for i in idxs if i in top_idx)
        out[lab] = (got, len(idxs), got / max(len(idxs), 1))
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    events = pd.read_csv(os.path.join(ROOT, "data", "raw_events.csv"))
    labels_df = pd.read_csv(os.path.join(ROOT, "data", "ground_truth_labels.csv"))
    feat = build_features(events).merge(labels_df, on="event_id")

    profiler = EntityProfiler.load()
    iso = IsolationForestBaseline.load()
    seq_det = SequenceDetector.load()
    chan = FeatureChannelScorer.load()

    results = {}
    for split in ["val", "test"]:
        sub = feat[feat["split"] == split].reset_index(drop=True)
        seq_mean, seq_peak, _ = seq_det.score(sub)
        dev = sub.apply(profiler.deviation_score, axis=1)
        baseline = np.array([d["combined"] for d in dev])
        iso_s = iso.score(sub)
        chan_raw, _ = chan.score(sub)
        chan_pct = chan.percentile_rank(chan_raw)
        results[split] = {
            "chan": chan_pct,
            "labels": sub["label"],
            "seq_pct": seq_det.percentile_rank(seq_mean, sub["entity_type"].values, "mean"),
            "peak_pct": seq_det.percentile_rank(seq_peak, sub["entity_type"].values, "peak"),
            "baseline": baseline,
            "iso": iso_s,
        }
        print(f"scored {split}: {len(sub):,} events")

    # ---- sweep on VAL only ----
    grid = []
    steps = [0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6]
    for sm, sp, ch, bl in itertools.product(steps, repeat=4):
        iso_w = round(1.0 - sm - sp - ch - bl, 3)
        if iso_w < 0 or iso_w > 0.4:
            continue
        if sm + sp < 0.2:      # the sequence detector must remain a meaningful signal
            continue
        grid.append({"seq_mean": sm, "seq_peak": sp, "channel": ch,
                     "baseline": bl, "iso": iso_w})

    v = results["val"]
    rows = []
    for w in grid:
        risk = compute_risk_score(v["seq_pct"], baseline_score=v["baseline"],
                                  iso_score=v["iso"], seq_peak_percentile=v["peak_pct"],
                                  channel_percentile=v["chan"], weights=w)
        m = evaluate(risk, v["labels"])
        rows.append({**w, **m})

    # Rank by macro recall (coverage across attack types), tie-break on PR-AUC.
    sweep = pd.DataFrame(rows).sort_values(["macro_recall", "pr_auc"], ascending=False)
    cols = ["seq_mean", "seq_peak", "channel", "baseline", "iso",
            "macro_recall", "types_covered", "pr_auc", "recall_at_budget", "fp_rate_at_budget"]
    print(f"\n=== weight sweep on VAL ({len(sweep)} combinations), ranked by macro recall ===")
    print(sweep[cols].head(10).round(4).to_string(index=False))

    print("\n--- for contrast, the same sweep ranked by global PR-AUC ---")
    print(sweep[cols].sort_values("pr_auc", ascending=False).head(5).round(4).to_string(index=False))

    best = sweep.iloc[0]
    best_w = {k: float(best[k]) for k in ["seq_mean", "seq_peak", "channel", "baseline", "iso"]}
    print(f"\nbest weights (by val macro recall): {best_w}")

    # ---- apply once to TEST ----
    t = results["test"]
    risk_test = compute_risk_score(t["seq_pct"], baseline_score=t["baseline"],
                                   iso_score=t["iso"], seq_peak_percentile=t["peak_pct"],
                                   channel_percentile=t["chan"], weights=best_w)
    test_metrics = evaluate(risk_test, t["labels"])
    print("\n=== held-out TEST with those weights ===")
    for k, val in test_metrics.items():
        print(f"  {k}: {val:.4f}" if isinstance(val, float) else f"  {k}: {val}")

    print("\nper-attack recall @ budget (TEST):")
    for lab, (got, tot, frac) in per_type_recall(risk_test, t["labels"]).items():
        print(f"  {lab:22s} {got:4d}/{tot:4d} = {frac*100:5.1f}%")

    # baseline comparison: mean-only fusion (what the system did before the peak term)
    old_w = {"seq_mean": 0.65, "seq_peak": 0.0, "channel": 0.0,
             "baseline": 0.20, "iso": 0.15}
    risk_old = compute_risk_score(t["seq_pct"], baseline_score=t["baseline"],
                                  iso_score=t["iso"], seq_peak_percentile=t["peak_pct"],
                                  channel_percentile=t["chan"], weights=old_w)
    old_metrics = evaluate(risk_old, t["labels"])
    print("\n=== comparison on TEST: before vs after ===")
    print(f"  PR-AUC          {old_metrics['pr_auc']:.4f}  ->  {test_metrics['pr_auc']:.4f}")
    print(f"  macro recall    {old_metrics['macro_recall']*100:.1f}%  ->  "
          f"{test_metrics['macro_recall']*100:.1f}%")
    print(f"  types covered   {old_metrics['types_covered']}/6  ->  "
          f"{test_metrics['types_covered']}/6")
    print(f"  recall@1%       {old_metrics['recall_at_budget']*100:.1f}%  ->  "
          f"{test_metrics['recall_at_budget']*100:.1f}%")
    print(f"  FP rate@1%      {old_metrics['fp_rate_at_budget']*100:.1f}%  ->  "
          f"{test_metrics['fp_rate_at_budget']*100:.1f}%")
    print("\n  (old = mean-only fusion, the configuration before the peak term existed)")

    out = {"best_weights": best_w, "test_metrics": test_metrics,
           "previous_weights": old_w, "previous_test_metrics": old_metrics}
    with open(os.path.join(ROOT, "eval", "fusion_tuning.json"), "w") as f:
        json.dump(out, f, indent=2)
    print("\nsaved eval/fusion_tuning.json")

    if args.apply:
        path = os.path.join(ROOT, "explain", "shap_layer.py")
        src = open(path).read()
        new_line = (f'RISK_WEIGHTS = {{"seq_mean": {best_w["seq_mean"]}, '
                    f'"seq_peak": {best_w["seq_peak"]}, '
                    f'"channel": {best_w["channel"]}, '
                    f'"baseline": {best_w["baseline"]}, "iso": {best_w["iso"]}}}')
        import re
        src = re.sub(r'RISK_WEIGHTS = \{[^}]*\}', new_line, src, count=1)
        open(path, "w").write(src)
        print(f"applied best weights to explain/shap_layer.py")


if __name__ == "__main__":
    main()
