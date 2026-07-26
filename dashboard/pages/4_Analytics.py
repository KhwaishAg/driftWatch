import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd
import plotly.express as px
import streamlit as st

from dashboard.utils import (
    accent_scale, hint, metric_cards, page_header, plotly_theme, setup_page, sidebar_footer,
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
