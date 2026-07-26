"""
Deliverable 5 — Explainability layer.

Per-alert feature attribution, combining two signals:

  1. TreeSHAP on the attack-type classifier — exact Shapley values for tree ensembles,
     answering "why this attack type?".
  2. Per-feature reconstruction error from the GRU detector's final timestep — answering
     "why was this flagged at all?".

Design decision (documented in the report): full SHAP is applied to the *classifier* only.
KernelSHAP on a recurrent autoencoder is prohibitively slow and, more importantly, an
analyst wants to know which behavioral signal deviated — which the per-feature
reconstruction error already gives directly and cheaply.

Usage:
    python explain/shap_layer.py       # demo: explain top alerts from the test split
"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from explain.reason_strings import build_reason, risk_band  # noqa: E402
from models.features import FEATURE_COLUMNS, FEATURE_LABELS  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

try:
    import shap
    HAS_SHAP = True
except ImportError:
    HAS_SHAP = False


class Explainer:
    """Produces ranked feature attributions and analyst-readable reasons per alert."""

    def __init__(self, classifier=None):
        self.classifier = classifier
        self._tree_explainer = None
        if classifier is not None and HAS_SHAP:
            try:
                self._tree_explainer = shap.TreeExplainer(classifier.model)
            except Exception as e:  # pragma: no cover - defensive
                print(f"[explain] TreeExplainer unavailable ({e}); "
                      f"falling back to feature importances.")

    # -- attribution --------------------------------------------------------
    def classifier_attributions(self, X: pd.DataFrame, predicted_idx=None) -> np.ndarray:
        """(n_samples, n_features) attribution matrix for the predicted class."""
        if self._tree_explainer is not None:
            sv = self._tree_explainer.shap_values(X)
            if isinstance(sv, list):  # older SHAP: list per class
                if predicted_idx is None:
                    return np.abs(np.array(sv)).mean(axis=0)
                return np.array([sv[int(c)][i] for i, c in enumerate(predicted_idx)])
            if sv.ndim == 3:  # newer SHAP: (n, features, classes)
                if predicted_idx is None:
                    return np.abs(sv).mean(axis=2)
                return np.array([sv[i, :, int(c)] for i, c in enumerate(predicted_idx)])
            return sv
        # Fallback: global importances broadcast across rows
        imp = getattr(self.classifier.model, "feature_importances_", np.ones(X.shape[1]))
        return np.tile(imp, (len(X), 1))

    @staticmethod
    def detector_attributions(feature_errors: np.ndarray) -> np.ndarray:
        """Per-feature reconstruction error, already aligned to FEATURE_COLUMNS."""
        return np.abs(feature_errors)

    # -- combination --------------------------------------------------------
    def explain_batch(self, X: pd.DataFrame, predicted_idx=None,
                      detector_feature_errors=None, top_k: int = 3):
        """Return a list of dicts: ranked contributing factors + a reason sentence."""
        clf_attr = self.classifier_attributions(X, predicted_idx) if self.classifier is not None \
            else np.zeros((len(X), len(FEATURE_COLUMNS)))

        det_attr = (self.detector_attributions(detector_feature_errors)
                    if detector_feature_errors is not None else np.zeros_like(clf_attr))

        # Normalize each source to 0-1 per row, then average. This keeps one source from
        # dominating purely because of scale.
        combined = _row_normalize(np.abs(clf_attr)) + _row_normalize(det_attr)

        results = []
        values = X.values
        for i in range(len(X)):
            order = np.argsort(-combined[i])
            ranked = [(FEATURE_COLUMNS[j], float(combined[i][j])) for j in order[:6]]
            fvals = {FEATURE_COLUMNS[j]: float(values[i][j]) for j in range(len(FEATURE_COLUMNS))}
            results.append({
                "top_features": ranked[:top_k],
                "all_ranked": ranked,
                "reason": build_reason(ranked, fvals, max_reasons=top_k),
            })
        return results


    # -- per-alert detail -----------------------------------------------------
    def explain_one(self, X_row: pd.DataFrame, predicted_idx=None,
                    detector_feature_errors=None, top_k: int = 8):
        """Full attribution breakdown for a single alert, for the Explainability page.

        Returns signed SHAP values (not absolute), because the direction matters to an
        analyst: a feature can argue *for* or *against* a given attack type, and a
        waterfall that hides the sign is much harder to reason about than one that
        shows it.
        """
        shap_vals = self.classifier_attributions(X_row, predicted_idx)[0]
        det = (np.abs(detector_feature_errors[0])
               if detector_feature_errors is not None else np.zeros_like(shap_vals))
        values = X_row.values[0]

        rows = []
        for j, name in enumerate(FEATURE_COLUMNS):
            rows.append({
                "feature": name,
                "label": FEATURE_LABELS.get(name, name.replace("_", " ")),
                "shap": float(shap_vals[j]),
                "detector_error": float(det[j]),
                "value": float(values[j]),
            })
        rows.sort(key=lambda r: abs(r["shap"]), reverse=True)

        base = 0.0
        if self._tree_explainer is not None:
            try:
                ev = self._tree_explainer.expected_value
                ev = np.asarray(ev).ravel()
                base = float(ev[int(predicted_idx[0])] if predicted_idx is not None and len(ev) > 1
                             else ev[0])
            except Exception:
                base = 0.0

        return {"base_value": base, "features": rows[:top_k], "all_features": rows}

    def counterfactual(self, feature_row: dict, top_features, max_items: int = 3):
        """What would have to be different for this alert not to fire.

        This is the question an analyst actually asks when triaging — "what would make me
        close this ticket?" — and it is answerable here because the notable-value
        thresholds in reason_strings are explicit rather than learned. Only features whose
        current value is genuinely notable are included, so we never suggest changing
        something that was not contributing.
        """
        from explain.reason_strings import NOTABLE, describe_feature

        out = []
        for name, _attr in top_features:
            val = float(feature_row.get(name, 0) or 0)
            thr = NOTABLE.get(name)
            if thr is None or val < thr:
                continue
            if name in ("fingerprint_mismatch", "auth_failed", "is_new_geo",
                        "is_new_ip", "is_off_hours", "is_cold_start"):
                out.append(f"if {describe_feature(name, val)} were not present")
            elif name == "geo_velocity_kmh":
                out.append(f"if travel speed were under {NOTABLE[name]:,.0f} km/h "
                           f"(currently {val:,.0f})")
            elif name == "ip_entity_fanout_1h":
                out.append(f"if this IP had touched fewer than {int(thr)} accounts "
                           f"(currently {int(val)})")
            else:
                out.append(f"if {describe_feature(name, val)} returned to this entity's norm")
            if len(out) >= max_items:
                break
        return out


def _row_normalize(a: np.ndarray) -> np.ndarray:
    rng = a.max(axis=1, keepdims=True) - a.min(axis=1, keepdims=True)
    rng[rng == 0] = 1.0
    return (a - a.min(axis=1, keepdims=True)) / rng


# ---------------------------------------------------------------------------
# Risk scoring — combines detector + baseline + classifier confidence into 0-100
# ---------------------------------------------------------------------------

# Fusion weights, tuned on the VALIDATION split only (see eval/tune_fusion.py).
# Selected by eval/tune_fusion.py on the VALIDATION split, ranked by macro recall
# (coverage across attack types) with global PR-AUC as tie-break. Held-out test result
# with these weights: PR-AUC 0.485, FP@1% 30.4%, 6/6 attack types surfaced.
RISK_WEIGHTS = {"seq_mean": 0.2, "seq_peak": 0.1, "channel": 0.5,
                "baseline": 0.0, "iso": 0.2}


def compute_risk_score(seq_percentile, baseline_score=None, iso_score=None,
                       seq_peak_percentile=None, channel_percentile=None, weights=None):
    """Blend available signals into an analyst-facing 0-100 risk score.

    All inputs are on a common 0-1 (or 0-100 percentile) scale so the weights below mean
    what they appear to mean.

    seq_percentile / seq_peak_percentile: this event's MEAN and PEAK reconstruction error,
    each expressed as a percentile of its entity_type's normal training distribution.
    Percentiles rather than raw ratios, because reconstruction-error scales differ
    substantially between entity types (service accounts reconstruct worse than users
    even when behaving normally).

    Why both mean and peak: the mean catches diffusely-odd behaviour, the peak catches a
    single extreme feature. Relying on the mean alone made sharp, rare signals invisible —
    device_spoofing recall at the top-1% budget was 0/191 before the peak term was added,
    even though its giveaway feature fired on 98.7% of those events.

    Deliberately NOT included: classifier confidence. The attack-type classifier is trained
    only on labeled anomalies (it has no "normal" class), so its confidence measures "which
    attack does this resemble," not "is this anomalous at all" — feeding it into the risk
    score inflated normal events that happened to resemble one attack type. It is still
    used for `predicted_type` and the reason string, just not for ranking.
    """
    w = dict(RISK_WEIGHTS if weights is None else weights)
    parts, used = [], []

    parts.append(np.clip(np.asarray(seq_percentile, dtype=float) / 100.0, 0, 1))
    used.append(w["seq_mean"])

    if seq_peak_percentile is not None:
        parts.append(np.clip(np.asarray(seq_peak_percentile, dtype=float) / 100.0, 0, 1))
        used.append(w["seq_peak"])
    if channel_percentile is not None:
        parts.append(np.clip(np.asarray(channel_percentile, dtype=float) / 100.0, 0, 1))
        used.append(w.get("channel", 0.0))
    if baseline_score is not None:
        parts.append(np.clip(np.asarray(baseline_score, dtype=float), 0, 1))
        used.append(w["baseline"])
    if iso_score is not None:
        parts.append(np.clip(np.asarray(iso_score, dtype=float), 0, 1))
        used.append(w["iso"])

    weights_arr = np.array(used) / np.sum(used)
    score = np.tensordot(weights_arr, np.vstack(parts), axes=1) * 100
    return np.clip(score, 0, 100)


def main():
    from models.classifier import AnomalyClassifier
    from models.features import build_features, get_feature_matrix

    events = pd.read_csv(os.path.join(ROOT, "data", "raw_events.csv"))
    labels = pd.read_csv(os.path.join(ROOT, "data", "ground_truth_labels.csv"))
    feat = build_features(events).merge(labels, on="event_id")
    test = feat[feat["split"] == "test"].reset_index(drop=True)

    seq_path = os.path.join(ROOT, "data", "seq_scores_test.csv")
    if os.path.exists(seq_path):
        test = test.merge(pd.read_csv(seq_path), on="event_id", how="left")
    else:
        test["seq_score"] = 0.0

    clf = AnomalyClassifier.load()
    X = get_feature_matrix(test)
    pred, conf = clf.predict_with_confidence(X)
    pred_idx = [clf.classes_.index(p) for p in pred]

    ferr_path = os.path.join(ROOT, "data", "seq_feature_errors_test.npy")
    ferrs = np.load(ferr_path) if os.path.exists(ferr_path) else None

    print(f"SHAP available: {HAS_SHAP}")
    explainer = Explainer(clf)

    # Explain the highest-scoring alerts
    top = test.nlargest(10, "seq_score")
    top_X = X.loc[top.index]
    top_idx = [pred_idx[i] for i in top.index]
    top_ferrs = ferrs[top.index.values] if ferrs is not None else None

    results = explainer.explain_batch(top_X, top_idx, top_ferrs)
    from models.sequence_model import SequenceDetector
    seq_det = SequenceDetector.load()
    seq_pct = seq_det.percentile_rank(top["seq_score"].values, top["entity_type"].values, "mean")
    risk = compute_risk_score(seq_pct)

    print("\n=== Top 10 alerts with explanations ===")
    for i, (idx, row) in enumerate(top.iterrows()):
        print(f"\n[{i+1}] entity={row['entity_id']} ({row['entity_type']})  "
              f"risk={risk[i]:.0f} ({risk_band(risk[i])})")
        print(f"    true_label={row['label']}  predicted={pred[idx]} (conf {conf[idx]:.2f})")
        print(f"    {results[i]['reason']}")
        print(f"    contributing: " + ", ".join(
            f"{n}={v:.2f}" for n, v in results[i]["top_features"]))


if __name__ == "__main__":
    main()
