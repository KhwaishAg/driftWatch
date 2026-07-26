"""
Concept-drift demonstration: does EntityProfiler's EWMA update actually absorb a
legitimate behavioral shift instead of flagging it forever?

Important, and disclosed deliberately: EntityProfiler.update() is real, tested code (see
models/baseline_profile.py), but eval/run_pipeline.py and dashboard/live_demo.py currently
only ever call EntityProfiler.fit() once on the training split and then score val/test with
that static profile — .update() is never invoked in the actual scoring path today. So this
script demonstrates a capability that works correctly on real data, not a behavior that is
currently active in the live/evaluated system. Wiring it into the scoring loop is a small,
well-scoped follow-up (walk each entity's events in time order, score-then-update per event)
that this script's logic doubles as a reference implementation for.

Usage:
    python eval/drift_decay_demo.py [entity_id]
    (defaults to scanning data/entity_meta.csv for a drift=True, non-cold-start entity)
"""
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from models.baseline_profile import EntityProfiler  # noqa: E402
from models.features import build_features  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def pick_entity(meta: pd.DataFrame, events: pd.DataFrame) -> str:
    candidates = meta[(meta["drift"]) & (~meta["cold_start"])]["entity_id"].tolist()
    # prefer one with a healthy amount of history on both sides of the drift window
    counts = events[events["entity_id"].isin(candidates)]["entity_id"].value_counts()
    return counts[counts >= 30].index[0]


def main():
    events = pd.read_csv(os.path.join(ROOT, "data", "raw_events.csv"))
    meta = pd.read_csv(os.path.join(ROOT, "data", "entity_meta.csv"))

    entity_id = sys.argv[1] if len(sys.argv) > 1 else pick_entity(meta, events)
    print(f"Entity: {entity_id}  "
          f"(drift={bool(meta.loc[meta.entity_id == entity_id, 'drift'].iloc[0])})")

    feat_all = build_features(events)
    ent = feat_all[feat_all["entity_id"] == entity_id].sort_values("timestamp").reset_index(drop=True)
    ent["timestamp"] = pd.to_datetime(ent["timestamp"])
    day0 = ent["timestamp"].min()
    ent["day"] = (ent["timestamp"] - day0).dt.days

    # Fit the profile on this entity's own early history only (mirrors the real system
    # fitting on the train split) — everything after is scored as an unseen live stream.
    seed = ent[ent["split"] == "train"]
    stream = ent[ent["split"] != "train"].reset_index(drop=True)
    if seed.empty or stream.empty:
        seed = ent.iloc[: len(ent) // 2]
        stream = ent.iloc[len(ent) // 2 :].reset_index(drop=True)

    profiler = EntityProfiler().fit(seed)
    print(f"Seeded profile from {len(seed)} events "
          f"(login_hour_mean={profiler.profiles[entity_id]['login_hour_mean']:.2f})\n")

    rows = []
    for _, event in stream.iterrows():
        score = profiler.deviation_score(event)
        rows.append({
            "day": int(event["day"]),
            "combined_score": round(score["combined"], 3),
            "hour_component": round(score["hour"], 3),
            "login_hour_mean_at_scoring_time": round(profiler.profiles[entity_id]["login_hour_mean"], 2),
        })
        profiler.update(entity_id, event)   # the decay step — never called in production today

    out = pd.DataFrame(rows)
    print(out.to_string(index=False))

    peak = out.loc[out["combined_score"].idxmax()]
    tail = out.tail(5)["combined_score"].mean()
    print(f"\nPeak deviation score: {peak['combined_score']:.3f} at day {int(peak['day'])}")
    print(f"Mean of last 5 scores after adaptation: {tail:.3f}")
    print(f"Decay ratio (tail / peak): {tail / max(peak['combined_score'], 1e-6):.2f}")

    out.to_csv(os.path.join(ROOT, "eval", "drift_decay_demo_output.csv"), index=False)
    print(f"\nSaved -> eval/drift_decay_demo_output.csv")


if __name__ == "__main__":
    main()
