"""
Deliverable 4 — Anomaly type classification.

The detector answers "is this anomalous?"; this answers "which attack does it resemble?".

Design notes:
  * Trained only on events the detector flags (or on labeled anomalies in training), so it
    is a *triage* model layered on top of detection, not a replacement for it.
  * Gradient-boosted trees (XGBoost, RandomForest fallback) — fast to train, natively
    handles mixed-scale features, and works with TreeSHAP for exact per-alert attribution.
  * `insider_drift` is deliberately kept as its own class rather than folded into "attack":
    the brief defines it as an ambiguous edge case for false-positive tuning, so an analyst
    seeing "insider_drift" should read it as "probably benign, review at leisure".
  * Class imbalance inside the anomaly set is handled with balanced sample weights.

Usage:
    python models/classifier.py
    python models/classifier.py --no-db
"""
import argparse
import os
import pickle
import sys

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import classification_report, confusion_matrix
from sklearn.utils.class_weight import compute_sample_weight

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from models.features import FEATURE_COLUMNS, build_features, get_feature_matrix  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAVED_DIR = os.path.join(ROOT, "models", "saved")

ATTACK_CLASSES = [
    "brute_force",
    "credential_stuffing",
    "device_spoofing",
    "exfiltration",
    "impossible_travel",
    "insider_drift",
    "lateral_movement",
]

try:
    from xgboost import XGBClassifier
    HAS_XGB = True
except ImportError:
    HAS_XGB = False


class AnomalyClassifier:
    """Multi-class attack-type classifier over engineered features."""

    def __init__(self, use_xgb: bool = True, random_state: int = 42):
        self.use_xgb = use_xgb and HAS_XGB
        self.random_state = random_state
        self.model = None
        self.classes_ = None
        self.feature_names = list(FEATURE_COLUMNS)

    def fit(self, X: pd.DataFrame, y: pd.Series):
        self.classes_ = sorted(y.unique())
        y_idx = pd.Categorical(y, categories=self.classes_).codes
        weights = compute_sample_weight("balanced", y_idx)

        if self.use_xgb:
            self.model = XGBClassifier(
                n_estimators=300, max_depth=6, learning_rate=0.15,
                subsample=0.9, colsample_bytree=0.9,
                objective="multi:softprob", num_class=len(self.classes_),
                random_state=self.random_state, n_jobs=-1, eval_metric="mlogloss",
                tree_method="hist",
            )
        else:
            self.model = RandomForestClassifier(
                n_estimators=400, max_depth=None, min_samples_leaf=2,
                random_state=self.random_state, n_jobs=-1, class_weight="balanced",
            )
        self.model.fit(X, y_idx, sample_weight=weights)
        return self

    def predict(self, X: pd.DataFrame):
        idx = self.model.predict(X)
        return np.array([self.classes_[int(i)] for i in idx])

    def predict_proba(self, X: pd.DataFrame):
        return self.model.predict_proba(X)

    def predict_with_confidence(self, X: pd.DataFrame):
        proba = self.predict_proba(X)
        idx = proba.argmax(axis=1)
        return (
            np.array([self.classes_[int(i)] for i in idx]),
            proba.max(axis=1),
        )

    def feature_importance(self) -> pd.Series:
        imp = getattr(self.model, "feature_importances_", None)
        if imp is None:
            return pd.Series(dtype=float)
        return pd.Series(imp, index=self.feature_names).sort_values(ascending=False)

    def save(self, path=None):
        path = path or os.path.join(SAVED_DIR, "classifier.pkl")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            pickle.dump({"model": self.model, "classes_": self.classes_,
                         "use_xgb": self.use_xgb, "feature_names": self.feature_names}, f)
        return path

    @classmethod
    def load(cls, path=None):
        path = path or os.path.join(SAVED_DIR, "classifier.pkl")
        with open(path, "rb") as f:
            s = pickle.load(f)
        obj = cls(use_xgb=s["use_xgb"])
        obj.model = s["model"]
        obj.classes_ = s["classes_"]
        obj.feature_names = s["feature_names"]
        return obj


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-db", action="store_true")
    args = parser.parse_args()

    events = pd.read_csv(os.path.join(ROOT, "data", "raw_events.csv"))
    labels = pd.read_csv(os.path.join(ROOT, "data", "ground_truth_labels.csv"))
    print(f"Building features for {len(events)} events...")
    feat = build_features(events).merge(labels, on="event_id")

    # Train the classifier on labeled anomalies from the training window only.
    train = feat[(feat["split"] == "train") & (feat["label"] != "normal")].reset_index(drop=True)
    test = feat[(feat["split"] == "test") & (feat["label"] != "normal")].reset_index(drop=True)

    print(f"Classifier training set: {len(train)} labeled anomalies")
    print(train["label"].value_counts().to_string())

    X_train, y_train = get_feature_matrix(train), train["label"]
    X_test, y_test = get_feature_matrix(test), test["label"]

    clf = AnomalyClassifier()
    print(f"\nFitting {'XGBoost' if clf.use_xgb else 'RandomForest'} classifier...")
    clf.fit(X_train, y_train)
    p = clf.save()
    print(f"Saved -> {p}")

    y_pred, conf = clf.predict_with_confidence(X_test)

    print(f"\n=== Attack-type classification report (test split, n={len(test)}) ===")
    print(classification_report(y_test, y_pred, zero_division=0))

    print("=== Confusion matrix ===")
    present = sorted(set(y_test) | set(y_pred))
    cm = confusion_matrix(y_test, y_pred, labels=present)
    cm_df = pd.DataFrame(cm, index=[f"true_{c}" for c in present],
                         columns=[f"pred_{c}" for c in present])
    print(cm_df.to_string())

    print("\n=== Top feature importances ===")
    print(clf.feature_importance().head(12).round(4).to_string())

    out_dir = os.path.join(ROOT, "eval")
    os.makedirs(out_dir, exist_ok=True)
    cm_df.to_csv(os.path.join(out_dir, "confusion_matrix.csv"))
    clf.feature_importance().to_csv(os.path.join(out_dir, "feature_importance.csv"))

    pred_df = test[["event_id", "label"]].copy()
    pred_df["predicted_type"] = y_pred
    pred_df["confidence"] = conf
    pred_df.to_csv(os.path.join(ROOT, "data", "classifier_preds_test.csv"), index=False)
    print(f"\nWrote predictions -> data/classifier_preds_test.csv")
    print(f"Wrote confusion matrix + importances -> eval/")


if __name__ == "__main__":
    main()
