import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd
import plotly.express as px
import streamlit as st

from dashboard.utils import (
    accent_scale, get_theme, hint, metric_cards, page_header, plotly_theme, setup_page,
    sidebar_footer,
)

setup_page("Analytics", icon="📈")
page_header(
    "Model Evaluation",
    "Metrics computed by eval/run_pipeline.py and models/classifier.py on held-out data.",
    icon="trending_up",
)

metrics_path = os.path.join(ROOT, "eval", "metrics.json")
cm_path = os.path.join(ROOT, "eval", "confusion_matrix.csv")
fi_path = os.path.join(ROOT, "eval", "feature_importance.csv")

if os.path.exists(metrics_path):
    with open(metrics_path) as f:
        metrics = json.load(f)

    st.markdown("##### Detection performance (val + test, semi-supervised detector)")
    budget_label = f"{metrics['alert_budget_pct']*100:.0f}%"
    metric_cards([
        ("PR-AUC", f"{metrics['pr_auc_hard_anomalies']:.3f}", "hard anomalies"),
        (f"FP Rate @ top {budget_label}",
         f"{metrics['false_positive_rate_at_budget']*100:.1f}%", "of shown alerts"),
        (f"Recall @ top {budget_label}",
         f"{metrics['recall_at_budget']*100:.1f}%", "of all true anomalies"),
        ("Alerts Generated", f"{metrics['n_alerts']:,}", "at this budget"),
        ("Cold-start Scored", f"{metrics['n_cold_start_scored']:,}", "via type prior"),
    ])
    hint(
        "<b>How to read these:</b> PR-AUC is the headline quality number under extreme class "
        "imbalance — ROC-AUC would look flatteringly high here and mean little. "
        "<b>FP rate at budget</b> is the honest cost: of the alerts an analyst actually sees, "
        "how many waste their time. <b>Recall at budget</b> is the honest benefit: how many "
        "real threats make it into that limited queue. "
        "<code>insider_drift</code> is excluded from the headline figure as a deliberately "
        "ambiguous edge case — see limitations below."
    )
else:
    st.warning("No eval/metrics.json found yet. Run `python eval/run_pipeline.py` locally.")

st.markdown("---")

left, right = st.columns(2)

with left:
    st.markdown("##### Confusion Matrix (attack-type classifier)")
    if os.path.exists(cm_path):
        cm = pd.read_csv(cm_path, index_col=0)
        cm.index = [i.replace("true_", "") for i in cm.index]
        cm.columns = [c.replace("pred_", "") for c in cm.columns]
        fig = px.imshow(cm, text_auto=True, aspect="auto",
                        color_continuous_scale=accent_scale())
        fig.update_layout(xaxis_title="Predicted", yaxis_title="True", height=440,
                          coloraxis_showscale=False)
        st.plotly_chart(plotly_theme(fig), use_container_width=True)
    else:
        st.caption("Run `python models/classifier.py` to generate this.")

with right:
    st.markdown("##### Top Feature Importances")
    if os.path.exists(fi_path):
        fi = pd.read_csv(fi_path, index_col=0).reset_index()
        fi.columns = ["feature", "importance"]
        fi = fi.sort_values("importance", ascending=True).tail(12)
        fig2 = px.bar(fi, x="importance", y="feature", orientation="h",
                      color="importance", color_continuous_scale=accent_scale())
        fig2.update_layout(height=440, xaxis_title="", yaxis_title="",
                           coloraxis_showscale=False)
        st.plotly_chart(plotly_theme(fig2), use_container_width=True)
    else:
        st.caption("Run `python models/classifier.py` to generate this.")

st.markdown("---")
st.markdown("##### Concept drift: does the baseline actually adapt?")
st.caption(
    "A real drifted entity's deviation score, walked forward in time with the EWMA baseline "
    "updating after every event (eval/drift_decay_demo.py). It climbs as the entity's "
    "behavior shifts, then decays back down as the profile absorbs the new normal — instead "
    "of staying elevated forever."
)
drift_path = os.path.join(ROOT, "eval", "drift_decay_demo_output.csv")
if os.path.exists(drift_path):
    dd = pd.read_csv(drift_path)
    t = get_theme()
    fig3 = px.line(dd, x="day", y="combined_score", markers=True)
    fig3.update_traces(line_color=t["accent"], marker=dict(color=t["accent"]))
    fig3.update_layout(height=280, xaxis_title="Day since entity's first event",
                       yaxis_title="Deviation score (0-1)", showlegend=False)
    st.plotly_chart(plotly_theme(fig3), use_container_width=True)
    peak_row = dd.loc[dd["combined_score"].idxmax()]
    tail_mean = dd.tail(5)["combined_score"].mean()
    st.caption(
        f"Peak {peak_row['combined_score']:.3f} at day {int(peak_row['day'])}, decaying to a "
        f"{tail_mean:.3f} average over the last 5 events — a "
        f"{tail_mean / peak_row['combined_score']:.0%} decay ratio. This signal is currently "
        f"informational only (0 weight in the fused risk score, see below) — kept transparent "
        f"rather than presented as something it isn't."
    )
else:
    st.caption("Run `python eval/drift_decay_demo.py` to generate this.")

st.markdown("---")
st.markdown("##### Latency & real-time streaming feasibility")
lat_path = os.path.join(ROOT, "eval", "latency_benchmark_results.json")
if os.path.exists(lat_path):
    with open(lat_path) as f:
        lat = json.load(f)
    stages = lat["stages_ms"]
    stage_order = ["profiler", "isolation_forest", "channel_scorer", "gru_sequence",
                   "classifier", "shap_explanation"]
    stage_labels = {
        "profiler": "Baseline profiler", "isolation_forest": "Isolation Forest",
        "channel_scorer": "Channel scorer", "gru_sequence": "GRU sequence",
        "classifier": "Classifier", "shap_explanation": "SHAP explanation",
    }
    lat_df = pd.DataFrame({
        "stage": [stage_labels[s] for s in stage_order],
        "mean_ms": [stages[s]["mean"] for s in stage_order],
    })
    left2, right2 = st.columns([3, 2])
    with left2:
        fig4 = px.bar(lat_df, x="mean_ms", y="stage", orientation="h",
                      color="mean_ms", color_continuous_scale=accent_scale())
        fig4.update_layout(height=280, xaxis_title="Mean latency (ms), single event",
                           yaxis_title="", coloraxis_showscale=False)
        st.plotly_chart(plotly_theme(fig4), use_container_width=True)
    with right2:
        metric_cards([
            ("Detection Latency", f"{stages['total_detection']['mean']:.1f}ms",
             "every event, no explanation"),
            ("+ Explanation", f"{stages['total_with_explanation']['mean']:.1f}ms",
             "alerted events only, ~top 1%"),
        ])
    stream = lat["streaming_simulation"]
    st.caption(
        f"Streaming simulation: {stream['n_events']} events arriving "
        f"{stream['simulated_arrival_gap_ms']:.0f}ms apart, scored on arrival "
        f"(eval/streaming_latency_benchmark.py). Mean scoring time "
        f"({stream['mean_scoring_ms']:.1f}ms) stays well under the arrival gap, so a real "
        f"streaming consumer at this rate never falls behind on CPU alone. Isolation Forest, "
        f"not the GRU, is the actual bottleneck per event."
    )
else:
    st.caption("Run `python eval/streaming_latency_benchmark.py` locally to generate this.")

st.markdown("---")
st.markdown("##### Known limitations")
st.markdown(
    "- Synthetic attacks are non-adaptive; a real adversary reacts to defenses, this generator does not.\n"
    "- Noise distributions are Gaussian, a simplification of real human/device variance.\n"
    "- Injection rates follow the brief's guidance (0.5-3% per type), not real incident base rates.\n"
    "- `insider_drift` is an intentionally ambiguous edge case, excluded from headline detection "
    "metrics and used instead for false-positive tuning, per the brief.\n"
    "- Full SHAP is applied to the attack-type classifier only; the sequence detector's explanations "
    "use per-feature reconstruction error, which is cheaper and, for an analyst, answers the more "
    "directly useful question of *which behavioral signal* deviated."
)

sidebar_footer()
