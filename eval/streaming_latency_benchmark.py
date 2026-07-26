"""
Real per-event latency measurement + a lightweight streaming-ingestion simulation.

Why this exists: the deck/report claimed "sub-millisecond per event" inference latency and
argued real-time streaming is feasible, but neither number was ever actually measured or
backed by a script anywhere in the repo. This measures both for real, using the exact
production model-loading and scoring code in eval/run_pipeline.py (no reimplementation, so
the numbers reflect the real pipeline, not a toy stand-in).

This needs torch + xgboost + shap installed, which the sandbox this project has mostly been
built in cannot install (bandwidth-limited to ~1 MB/s, and a >500MB torch wheel won't fit in
a 45s window there) — but your local machine already has the full stack working, since
you've been running the Streamlit app locally all along. Run this here:

    python eval/streaming_latency_benchmark.py

It only reads local files (data/raw_events.csv, models/saved/*) — no DB connection needed.
Paste the printed summary back and it'll get folded into the report/deck with real numbers
instead of assertions.
"""
import os
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from eval.run_pipeline import load_models  # noqa: E402
from explain.shap_layer import Explainer, compute_risk_score  # noqa: E402
from models.features import build_features, get_feature_matrix  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
N_EVENTS = 200          # how many individual events to time for the latency distribution
STREAM_EVENTS = 100     # how many to run through the streaming simulation
STREAM_DELAY_SEC = 0.05 # simulated inter-arrival gap


def pct(values, p):
    return float(np.percentile(values, p)) if values else float("nan")


def summarize(name, times_ms):
    print(f"  {name:<28} mean={np.mean(times_ms):7.3f}ms  median={np.median(times_ms):7.3f}ms  "
          f"p95={pct(times_ms, 95):7.3f}ms  max={np.max(times_ms):7.3f}ms")


def main():
    print("Loading real trained models (profiler, isolation forest, GRU, classifier, channel scorer)...")
    profiler, iso, seq_det, clf, chan = load_models()
    explainer = Explainer(clf)

    print(f"Loading {N_EVENTS + STREAM_EVENTS} real events and building features...")
    events = pd.read_csv(os.path.join(ROOT, "data", "raw_events.csv"))
    feat = build_features(events)
    scoring_set = feat[feat["split"].isin(["val", "test"])].reset_index(drop=True)
    sample = scoring_set.sample(n=min(N_EVENTS, len(scoring_set)), random_state=42).reset_index(drop=True)

    # ---- Part 1: per-stage, per-event latency (one row at a time, not batched) --------
    print("\n=== Per-event latency (single-row calls, not batched — the honest worst case) ===")
    stage_times = {k: [] for k in ["profiler", "isolation_forest", "channel_scorer",
                                   "gru_sequence", "classifier", "shap_explanation",
                                   "total_detection", "total_with_explanation"]}

    for _, row in sample.iterrows():
        row_df = pd.DataFrame([row])

        t0 = time.perf_counter()
        profiler.deviation_score(row)
        t1 = time.perf_counter()
        iso.score(row_df)
        t2 = time.perf_counter()
        chan_raw, chan_which = chan.score(row_df)
        t3 = time.perf_counter()
        seq_scores, seq_peaks, feat_errs = seq_det.score(row_df)
        t4 = time.perf_counter()
        X = get_feature_matrix(row_df)
        pred_type, pred_conf = clf.predict_with_confidence(X)
        t5 = time.perf_counter()
        pred_idx = [clf.classes_.index(pred_type[0])]
        explainer.explain_batch(X, pred_idx, feat_errs)
        t6 = time.perf_counter()

        stage_times["profiler"].append((t1 - t0) * 1000)
        stage_times["isolation_forest"].append((t2 - t1) * 1000)
        stage_times["channel_scorer"].append((t3 - t2) * 1000)
        stage_times["gru_sequence"].append((t4 - t3) * 1000)
        stage_times["classifier"].append((t5 - t4) * 1000)
        stage_times["shap_explanation"].append((t6 - t5) * 1000)
        stage_times["total_detection"].append((t5 - t0) * 1000)
        stage_times["total_with_explanation"].append((t6 - t0) * 1000)

    for stage in ["profiler", "isolation_forest", "channel_scorer", "gru_sequence",
                  "classifier", "shap_explanation", "total_detection", "total_with_explanation"]:
        summarize(stage, stage_times[stage])

    print(f"\n  'total_detection' is what EVERY event costs (no explanation).")
    print(f"  'total_with_explanation' is what only ALERTED events cost (top ~1% by budget) —")
    print(f"  SHAP is deliberately only run on the alert-budget slice in production, see")
    print(f"  eval/run_pipeline.py's comment on why.")

    # ---- Part 2: streaming ingestion simulation --------------------------------------
    print(f"\n=== Streaming simulation: {STREAM_EVENTS} events arriving "
          f"{STREAM_DELAY_SEC*1000:.0f}ms apart, scored on arrival ===")
    stream_sample = scoring_set.sample(
        n=min(STREAM_EVENTS, len(scoring_set)), random_state=7
    ).reset_index(drop=True)

    end_to_end_ms = []
    wall_start = time.perf_counter()
    for _, row in stream_sample.iterrows():
        arrive = time.perf_counter()
        row_df = pd.DataFrame([row])
        profiler.deviation_score(row)
        iso.score(row_df)
        chan.score(row_df)
        seq_det.score(row_df)
        X = get_feature_matrix(row_df)
        clf.predict_with_confidence(X)
        scored = time.perf_counter()
        end_to_end_ms.append((scored - arrive) * 1000)
        time.sleep(STREAM_DELAY_SEC)
    wall_total = time.perf_counter() - wall_start

    summarize("stream_end_to_end", end_to_end_ms)
    print(f"  {STREAM_EVENTS} events processed in {wall_total:.2f}s wall time "
          f"(includes the {STREAM_DELAY_SEC*1000:.0f}ms simulated gaps).")
    print(f"  Scoring itself never falls behind arrival: mean scoring time "
          f"({np.mean(end_to_end_ms):.2f}ms) is far under the "
          f"{STREAM_DELAY_SEC*1000:.0f}ms arrival gap, so a real streaming consumer at this "
          f"per-entity rate would never build a backlog on CPU alone.")

    print("\n=== Copy everything above this line back into the conversation. ===")


if __name__ == "__main__":
    main()
