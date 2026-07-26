"""Generate the report figures from real project data."""
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

ROOT = "/sessions/fervent-adoring-ritchie/mnt/HoneyWell/driftwatch"
OUT = os.path.join(ROOT, "report", "figures")
os.makedirs(OUT, exist_ok=True)

ACCENT = "#5b5bd6"
INK = "#1a1a1a"
MUTED = "#6b7280"
plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 9,
    "axes.edgecolor": "#cfd4dc", "axes.labelcolor": INK,
    "xtick.color": MUTED, "ytick.color": MUTED, "text.color": INK,
})


# ---------- Figure 1: system architecture flow ----------
def architecture():
    fig, ax = plt.subplots(figsize=(7.6, 4.3), dpi=220)
    ax.set_xlim(0, 10); ax.set_ylim(0, 10); ax.axis("off")

    def box(x, y, w, h, label, fill="#ffffff", edge=INK, fs=9, weight="normal"):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.06,rounding_size=0.12",
                                    fc=fill, ec=edge, lw=1.1))
        ax.text(x + w / 2, y + h / 2, label, ha="center", va="center",
                fontsize=fs, fontweight=weight, color=INK)

    def arrow(x1, y1, x2, y2):
        ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>",
                                     mutation_scale=11, lw=1.1, color=INK,
                                     shrinkA=0, shrinkB=0))

    box(3.0, 8.9, 4.0, 0.75, "Synthetic Access-Log Generator\n121,215 events / 1,500 entities", fs=8.5)
    arrow(5.0, 8.9, 5.0, 8.35)
    box(3.0, 7.6, 4.0, 0.75, "Feature Engineering\n19 entity-scoped behavioural features", fs=8.5)
    arrow(5.0, 7.6, 5.0, 7.05)

    # detector block
    ax.add_patch(FancyBboxPatch((1.15, 3.95), 5.5, 3.0,
                                boxstyle="round,pad=0.08,rounding_size=0.15",
                                fc="#f6f7fb", ec=INK, lw=1.2))
    ax.text(1.45, 6.62, "Detection Models  (trained on normal traffic only)",
            fontsize=8.6, fontweight="bold", va="center")
    box(1.45, 5.82, 4.9, 0.6, "Baseline Profiler  —  per-entity EWMA + cold-start prior", fs=8)
    box(1.45, 5.12, 4.9, 0.6, "GRU Sequence Autoencoder  —  reconstruction error", fs=8)
    box(1.45, 4.42, 4.9, 0.6, "Isolation Forest  +  Channel Deviation Scorer", fs=8)

    box(7.35, 4.95, 2.2, 0.95, "Evaluation\nPR-AUC · recall\n@ 1% budget", fill="#eef0fa", fs=8)
    arrow(6.65, 5.45, 7.35, 5.45)
    arrow(8.45, 4.95, 8.45, 3.05)

    arrow(3.9, 3.95, 3.9, 3.35)
    box(1.6, 2.55, 4.6, 0.8, "Risk Fusion  →  Top-1% Alert Budget\nchannel 0.5 · seq 0.2+0.1 · iso 0.2", fs=8.3)
    arrow(6.2, 2.95, 8.45, 2.95) if False else None
    arrow(8.45, 3.05, 6.25, 2.95)

    arrow(3.9, 2.55, 3.9, 1.95)
    box(1.6, 1.15, 4.6, 0.8, "Attack-Type Classifier (XGBoost)\n+ SHAP Explanation Layer", fs=8.3)
    arrow(6.2, 1.55, 7.0, 1.55)
    box(7.0, 1.15, 2.55, 0.8, "Postgres →\nAnalyst Dashboard", fill="#eef0fa", fs=8.3)

    fig.tight_layout(pad=0.2)
    fig.savefig(os.path.join(OUT, "architecture.png"), bbox_inches="tight",
                facecolor="white")
    plt.close(fig)


# ---------- Figure 2: per-attack-type recall ----------
def per_type():
    m = json.load(open(os.path.join(ROOT, "eval", "metrics.json")))
    d = m["global_ranking_baseline"]["per_type_recall"]
    labels = {"credential_stuffing": "Credential stuffing", "brute_force": "Brute force",
              "impossible_travel": "Impossible travel", "lateral_movement": "Lateral movement",
              "device_spoofing": "Device spoofing", "exfiltration": "Exfiltration"}
    items = sorted(d.items(), key=lambda kv: kv[1])
    fig, ax = plt.subplots(figsize=(6.4, 2.5), dpi=220)
    vals = [v * 100 for _, v in items]
    bars = ax.barh([labels[k] for k, _ in items], vals, color=ACCENT, height=0.62)
    for b, v in zip(bars, vals):
        ax.text(b.get_width() + 1.2, b.get_y() + b.get_height() / 2,
                f"{v:.1f}%", va="center", fontsize=8.5, color=INK)
    ax.set_xlim(0, 75)
    ax.set_xlabel("Recall at the top-1% alert budget (%)", fontsize=8.5)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    fig.tight_layout(pad=0.3)
    fig.savefig(os.path.join(OUT, "per_type_recall.png"), bbox_inches="tight", facecolor="white")
    plt.close(fig)


# ---------- Figure 3: latency breakdown ----------
def latency():
    lat = json.load(open(os.path.join(ROOT, "eval", "latency_benchmark_results.json")))
    s = lat["stages_ms"]
    order = ["profiler", "channel_scorer", "gru_sequence", "classifier",
             "shap_explanation", "isolation_forest"]
    names = {"profiler": "Baseline profiler", "channel_scorer": "Channel scorer",
             "gru_sequence": "GRU sequence", "classifier": "Classifier",
             "shap_explanation": "SHAP explanation", "isolation_forest": "Isolation Forest"}
    vals = [s[k]["mean"] for k in order]
    fig, ax = plt.subplots(figsize=(6.4, 2.4), dpi=220)
    bars = ax.barh([names[k] for k in order], vals,
                   color=["#a5b4fc"] * 5 + [ACCENT], height=0.62)
    for b, v in zip(bars, vals):
        ax.text(b.get_width() + 0.35, b.get_y() + b.get_height() / 2,
                f"{v:.1f} ms", va="center", fontsize=8.5, color=INK)
    ax.set_xlim(0, 21)
    ax.set_xlabel("Mean latency per single event (ms), CPU only", fontsize=8.5)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    fig.tight_layout(pad=0.3)
    fig.savefig(os.path.join(OUT, "latency.png"), bbox_inches="tight", facecolor="white")
    plt.close(fig)


# ---------- Figure 4: concept-drift decay ----------
def drift():
    dd = pd.read_csv(os.path.join(ROOT, "eval", "drift_decay_demo_output.csv"))
    fig, ax = plt.subplots(figsize=(6.4, 2.3), dpi=220)
    ax.plot(dd["day"], dd["combined_score"], color=ACCENT, lw=1.4,
            marker="o", ms=3, mfc=ACCENT, mec=ACCENT)
    peak = dd.loc[dd["combined_score"].idxmax()]
    ax.annotate(f"peak {peak['combined_score']:.3f}",
                xy=(peak["day"], peak["combined_score"]),
                xytext=(peak["day"] - 9, peak["combined_score"] + 0.03),
                fontsize=8, color=INK,
                arrowprops=dict(arrowstyle="->", lw=0.8, color=MUTED))
    tail = dd.tail(5)["combined_score"].mean()
    ax.axhline(tail, color=MUTED, ls="--", lw=0.9)
    ax.text(dd["day"].max(), tail - 0.035, f"tail mean {tail:.3f}",
            ha="right", fontsize=8, color=MUTED)
    ax.set_xlabel("Day since the entity's first event", fontsize=8.5)
    ax.set_ylabel("Deviation score", fontsize=8.5)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    fig.tight_layout(pad=0.3)
    fig.savefig(os.path.join(OUT, "drift_decay.png"), bbox_inches="tight", facecolor="white")
    plt.close(fig)


architecture()
per_type()
latency()
drift()
print("figures written to", OUT)
for f in sorted(os.listdir(OUT)):
    print(" ", f, os.path.getsize(os.path.join(OUT, f)))
