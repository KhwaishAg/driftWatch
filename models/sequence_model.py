"""
Deliverable 3 — Sequence-aware detection model.

A GRU autoencoder trained on NORMAL-ONLY session sequences, one model per entity_type.
Anomaly score = reconstruction error: sequences that don't look like the normal behavioral
rhythm for that entity type reconstruct poorly.

Why this design, mapped to the brief's required challenges:

  * Sequential/behavioral data — the model consumes a window of the entity's last
    SEQ_LEN events (ordered), not a static snapshot, so it can learn temporal rhythm and
    catch slow multi-event patterns like low-and-slow exfiltration and lateral movement.

  * Extreme class imbalance — training is semi-supervised (normal sequences only). We never
    need labeled attacks to fit the detector, so a 4%-positive dataset is not a problem;
    labels are used only for evaluation.

  * Concept drift — scoring is done against an EWMA-normalized feature stream (see
    `DriftNormalizer`), so an entity whose behavior legitimately shifts has its statistics
    tracked rather than being permanently flagged.

  * Cold-start — entities with no history are scored by their entity_type model, which is
    trained on the whole population of that type. A brand-new edge_device is still scorable.

Kept intentionally small (1 layer, 32 hidden units) to train on CPU in minutes.

Usage:
    python models/sequence_model.py                 # train + score, writes alerts to Postgres
    python models/sequence_model.py --no-db
    python models/sequence_model.py --epochs 8
"""
import argparse
import os
import pickle
import sys

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from models.features import FEATURE_COLUMNS, build_features, get_feature_matrix  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAVED_DIR = os.path.join(ROOT, "models", "saved")

SEQ_LEN = 8          # events per sequence window
HIDDEN_DIM = 32
LATENT_DIM = 16
BATCH_SIZE = 256
DEFAULT_EPOCHS = 6
LR = 1e-3
SEED = 42

torch.manual_seed(SEED)
np.random.seed(SEED)


# ---------------------------------------------------------------------------
# Drift-aware normalization
# ---------------------------------------------------------------------------

class DriftNormalizer:
    """Per-entity exponentially-weighted feature normalization.

    Instead of freezing a global scaler at training time (which would make every drifted
    entity look anomalous forever), each entity's running mean/var is updated with decay.
    Features are expressed as deviations from the entity's *recent* normal.
    """

    def __init__(self, n_features: int, alpha: float = 0.05):
        self.alpha = alpha
        self.n_features = n_features
        self.global_mean = np.zeros(n_features)
        self.global_std = np.ones(n_features)
        self.entity_state = {}  # entity_id -> [mean, var]

    def fit_global(self, X: np.ndarray):
        self.global_mean = X.mean(axis=0)
        self.global_std = X.std(axis=0)
        self.global_std[self.global_std < 1e-6] = 1.0
        return self

    def transform_stream(self, X: np.ndarray, entity_ids: np.ndarray, update: bool = True):
        """Causally normalize each row against that entity's running stats.

        Falls back to global stats for unseen (cold-start) entities.
        """
        out = np.zeros_like(X, dtype=np.float32)
        a = self.alpha
        for i in range(len(X)):
            eid = entity_ids[i]
            row = X[i]
            state = self.entity_state.get(eid)
            if state is None:
                mean, std = self.global_mean, self.global_std
            else:
                mean, var = state
                std = np.sqrt(np.maximum(var, 1e-6))
            out[i] = (row - mean) / np.maximum(std, 1e-6)
            if update:
                if state is None:
                    self.entity_state[eid] = [row.astype(float).copy(),
                                              (self.global_std ** 2).copy()]
                else:
                    mean, var = state
                    new_mean = (1 - a) * mean + a * row
                    new_var = (1 - a) * var + a * (row - new_mean) ** 2
                    self.entity_state[eid] = [new_mean, new_var]
        return np.clip(out, -10, 10)

    def save(self, path):
        with open(path, "wb") as f:
            pickle.dump({"alpha": self.alpha, "n_features": self.n_features,
                         "global_mean": self.global_mean, "global_std": self.global_std,
                         "entity_state": self.entity_state}, f)

    @classmethod
    def load(cls, path):
        with open(path, "rb") as f:
            s = pickle.load(f)
        obj = cls(s["n_features"], s["alpha"])
        obj.global_mean = s["global_mean"]
        obj.global_std = s["global_std"]
        obj.entity_state = s["entity_state"]
        return obj


# ---------------------------------------------------------------------------
# Model
# ---------------------------------------------------------------------------

class GRUAutoencoder(nn.Module):
    def __init__(self, n_features, hidden_dim=HIDDEN_DIM, latent_dim=LATENT_DIM):
        super().__init__()
        self.encoder = nn.GRU(n_features, hidden_dim, batch_first=True)
        self.to_latent = nn.Linear(hidden_dim, latent_dim)
        self.from_latent = nn.Linear(latent_dim, hidden_dim)
        self.decoder = nn.GRU(hidden_dim, hidden_dim, batch_first=True)
        self.output = nn.Linear(hidden_dim, n_features)

    def forward(self, x):
        _, h = self.encoder(x)                       # h: (1, B, H)
        z = self.to_latent(h.squeeze(0))             # (B, L)
        h2 = torch.tanh(self.from_latent(z)).unsqueeze(1)   # (B, 1, H)
        repeated = h2.repeat(1, x.size(1), 1)        # (B, T, H)
        dec, _ = self.decoder(repeated)
        return self.output(dec)


# ---------------------------------------------------------------------------
# Sequence construction
# ---------------------------------------------------------------------------

def build_sequences(X: np.ndarray, entity_ids: np.ndarray, seq_len=SEQ_LEN):
    """Sliding windows of the last `seq_len` events per entity.

    Returns (sequences, index_of_last_event_in_each_sequence). Entities with fewer than
    seq_len events are left-padded by repeating their first event, so short-history and
    cold-start entities are still scorable.
    """
    seqs, last_idx = [], []
    order = np.argsort(entity_ids, kind="stable")
    for eid in pd.unique(entity_ids[order]):
        idxs = np.where(entity_ids == eid)[0]
        if len(idxs) == 0:
            continue
        feats = X[idxs]
        for j in range(len(idxs)):
            start = max(0, j - seq_len + 1)
            window = feats[start:j + 1]
            if len(window) < seq_len:
                pad = np.repeat(window[:1], seq_len - len(window), axis=0)
                window = np.vstack([pad, window])
            seqs.append(window)
            last_idx.append(idxs[j])
    return np.array(seqs, dtype=np.float32), np.array(last_idx)


def train_model(X_seq, n_features, epochs=DEFAULT_EPOCHS, verbose=True):
    model = GRUAutoencoder(n_features)
    opt = torch.optim.Adam(model.parameters(), lr=LR)
    lossf = nn.MSELoss()
    ds = TensorDataset(torch.from_numpy(X_seq))
    dl = DataLoader(ds, batch_size=BATCH_SIZE, shuffle=True)
    model.train()
    for ep in range(epochs):
        total = 0.0
        for (batch,) in dl:
            opt.zero_grad()
            recon = model(batch)
            loss = lossf(recon, batch)
            loss.backward()
            opt.step()
            total += loss.item() * len(batch)
        if verbose:
            print(f"    epoch {ep+1}/{epochs}  loss={total/len(ds):.4f}")
    return model


@torch.no_grad()
def reconstruction_error(model, X_seq, batch_size=512):
    """Returns (mean_error, peak_error, per_feature_error_at_final_timestep).

    Two complementary summaries of the same reconstruction:

      * mean_error — average squared error over all timesteps and features. Good at
        catching behaviour that is diffusely wrong across many signals.

      * peak_error — the single largest per-feature squared error on the final timestep
        (the event actually being scored). This exists because the mean dilutes sharp,
        rare signals: a device-spoofing event flips one binary feature
        (fingerprint_mismatch) in one timestep of an 8x19 window, so its contribution to
        the mean is ~1/152 of the total and vanishes into the noise. Measured consequence
        before this was added: device_spoofing recall at the top-1% alert budget was
        0/191, despite fingerprint_mismatch firing on 98.7% of those events.

    Keeping both lets the risk score react to "lots of things slightly off" AND
    "one thing very wrong", which are genuinely different kinds of suspicious.
    """
    model.eval()
    errs, peaks, feat_errs = [], [], []
    for i in range(0, len(X_seq), batch_size):
        batch = torch.from_numpy(X_seq[i:i + batch_size])
        recon = model(batch)
        se = (recon - batch) ** 2
        errs.append(se.mean(dim=(1, 2)).numpy())
        last = se[:, -1, :]                      # final timestep = the event being scored
        peaks.append(last.max(dim=1).values.numpy())
        feat_errs.append(last.numpy())
    return np.concatenate(errs), np.concatenate(peaks), np.concatenate(feat_errs)


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------

class SequenceDetector:
    def __init__(self):
        self.models = {}          # entity_type -> GRUAutoencoder
        self.normalizer = None
        self.thresholds = {}      # entity_type -> float (95th pct of normal train error)
        self.percentiles = {}     # entity_type -> 101 breakpoints of normal MEAN error
        self.peak_percentiles = {}  # entity_type -> 101 breakpoints of normal PEAK error

    def fit(self, feat_df: pd.DataFrame, epochs=DEFAULT_EPOCHS):
        X_all = get_feature_matrix(feat_df).values.astype(np.float32)
        self.normalizer = DriftNormalizer(X_all.shape[1]).fit_global(X_all)
        Xn = self.normalizer.transform_stream(X_all, feat_df["entity_id"].values, update=True)

        for etype in feat_df["entity_type"].unique():
            mask = (feat_df["entity_type"] == etype).values
            sub_X, sub_ids = Xn[mask], feat_df["entity_id"].values[mask]
            seqs, _ = build_sequences(sub_X, sub_ids)
            print(f"  [{etype}] {len(seqs)} training sequences")
            model = train_model(seqs, sub_X.shape[1], epochs=epochs)
            errs, peaks, _ = reconstruction_error(model, seqs)
            self.models[etype] = model
            self.thresholds[etype] = float(np.percentile(errs, 95))
            self.peak_percentiles[etype] = np.percentile(peaks, np.linspace(0, 100, 101))
            # Store the full normal-error distribution shape so any future score can be
            # converted into "how unusual is this FOR THIS ENTITY TYPE, as a percentile of
            # its own normal training distribution" — this is what makes risk scores
            # comparable across entity types whose raw reconstruction-error scales differ
            # (e.g. edge_device vs user), instead of a single global threshold*k cutoff.
            self.percentiles[etype] = np.percentile(errs, np.linspace(0, 100, 101))
        return self

    def percentile_rank(self, scores, entity_types, kind="mean") -> np.ndarray:
        """Map raw reconstruction errors to a 0-100 percentile against each event's
        entity_type's normal training distribution. Unknown types get a neutral 50.

        kind="mean" ranks against the mean-error distribution, kind="peak" against the
        peak-error distribution — they have different scales so they need separate
        calibration curves.
        """
        table = self.percentiles if kind == "mean" else self.peak_percentiles
        scores = np.asarray(scores, dtype=float)
        entity_types = np.asarray(entity_types)
        out = np.full(len(scores), 50.0)
        breakpoints = np.linspace(0, 100, 101)
        for etype in np.unique(entity_types):
            mask = entity_types == etype
            pct = table.get(etype)
            if pct is None:
                continue
            out[mask] = np.interp(scores[mask], pct, breakpoints, left=0, right=100)
        return out

    def score(self, feat_df: pd.DataFrame):
        """Returns (mean_scores, peak_scores, per_feature_errors) aligned to feat_df rows."""
        X_all = get_feature_matrix(feat_df).values.astype(np.float32)
        Xn = self.normalizer.transform_stream(X_all, feat_df["entity_id"].values, update=True)
        scores = np.zeros(len(feat_df))
        peak_scores = np.zeros(len(feat_df))
        feat_errors = np.zeros((len(feat_df), X_all.shape[1]))
        for etype in feat_df["entity_type"].unique():
            mask = (feat_df["entity_type"] == etype).values
            idx_map = np.where(mask)[0]
            model = self.models.get(etype)
            if model is None:  # unseen entity type -> fall back to any available model
                model = next(iter(self.models.values()))
            seqs, last_idx = build_sequences(Xn[mask], feat_df["entity_id"].values[mask])
            errs, peaks, ferrs = reconstruction_error(model, seqs)
            scores[idx_map[last_idx]] = errs
            peak_scores[idx_map[last_idx]] = peaks
            feat_errors[idx_map[last_idx]] = ferrs
        return scores, peak_scores, feat_errors

    def save(self, dirpath=None):
        dirpath = dirpath or SAVED_DIR
        os.makedirs(dirpath, exist_ok=True)
        for etype, m in self.models.items():
            torch.save(m.state_dict(), os.path.join(dirpath, f"gru_{etype}.pt"))
        self.normalizer.save(os.path.join(dirpath, "drift_normalizer.pkl"))
        with open(os.path.join(dirpath, "seq_thresholds.pkl"), "wb") as f:
            pickle.dump(self.thresholds, f)
        with open(os.path.join(dirpath, "seq_percentiles.pkl"), "wb") as f:
            pickle.dump(self.percentiles, f)
        with open(os.path.join(dirpath, "seq_peak_percentiles.pkl"), "wb") as f:
            pickle.dump(self.peak_percentiles, f)
        return dirpath

    @classmethod
    def load(cls, dirpath=None, n_features=len(FEATURE_COLUMNS)):
        dirpath = dirpath or SAVED_DIR
        obj = cls()
        obj.normalizer = DriftNormalizer.load(os.path.join(dirpath, "drift_normalizer.pkl"))
        with open(os.path.join(dirpath, "seq_thresholds.pkl"), "rb") as f:
            obj.thresholds = pickle.load(f)
        pct_path = os.path.join(dirpath, "seq_percentiles.pkl")
        if os.path.exists(pct_path):
            with open(pct_path, "rb") as f:
                obj.percentiles = pickle.load(f)
        else:
            # Backward-compat: older saved models won't have this file. Fall back to a
            # crude linear approximation from the threshold alone until retrained.
            obj.percentiles = {
                et: np.linspace(0, thr * 4, 101) for et, thr in obj.thresholds.items()
            }
        peak_path = os.path.join(dirpath, "seq_peak_percentiles.pkl")
        if os.path.exists(peak_path):
            with open(peak_path, "rb") as f:
                obj.peak_percentiles = pickle.load(f)
        else:
            obj.peak_percentiles = dict(obj.percentiles)
        for fn in os.listdir(dirpath):
            if fn.startswith("gru_") and fn.endswith(".pt"):
                etype = fn[4:-3]
                m = GRUAutoencoder(n_features)
                m.load_state_dict(torch.load(os.path.join(dirpath, fn)))
                m.eval()
                obj.models[etype] = m
        return obj


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--epochs", type=int, default=DEFAULT_EPOCHS)
    parser.add_argument("--no-db", action="store_true")
    args = parser.parse_args()

    events = pd.read_csv(os.path.join(ROOT, "data", "raw_events.csv"))
    labels = pd.read_csv(os.path.join(ROOT, "data", "ground_truth_labels.csv"))
    print(f"Building features for {len(events)} events...")
    feat = build_features(events).merge(labels, on="event_id")

    train_normal = feat[(feat["split"] == "train") & (feat["label"] == "normal")].reset_index(drop=True)
    print(f"Training GRU autoencoders on {len(train_normal)} normal training events "
          f"(semi-supervised: no attack labels used).")

    det = SequenceDetector().fit(train_normal, epochs=args.epochs)
    det.save()
    print(f"Saved sequence models -> {SAVED_DIR}")
    print("Per-type 95th-pct thresholds:", {k: round(v, 4) for k, v in det.thresholds.items()})

    test = feat[feat["split"] == "test"].reset_index(drop=True)
    scores, peaks, feat_errs = det.score(test)
    test["seq_score"] = scores
    test["seq_peak"] = peaks

    print("\nReconstruction error by label (test split):")
    print(test.groupby("label")[["seq_score", "seq_peak"]]
              .agg(["mean", "count"]).round(4).to_string())

    out = test[["event_id", "seq_score", "seq_peak"]].copy()
    out.to_csv(os.path.join(ROOT, "data", "seq_scores_test.csv"), index=False)
    np.save(os.path.join(ROOT, "data", "seq_feature_errors_test.npy"), feat_errs)
    print(f"\nWrote seq scores -> data/seq_scores_test.csv")


if __name__ == "__main__":
    main()
