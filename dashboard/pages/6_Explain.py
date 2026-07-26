import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard.utils import (
    badge_html, empty_state, get_theme, hint, load_alerts, load_entity_profiles,
    metric_cards, page_header, plotly_theme, relative_risk_bands, render_html,
    risk_colors, setup_page, sidebar_footer,
)

setup_page("Explain", icon="🧠")
page_header(
    "Why This Alert Fired",
    "Full attribution for a single alert — the signals that raised it, the features that "
    "chose its attack type, and what would have to change for it to go away.",
    icon="lightbulb",
)

alerts = load_alerts()

if alerts.empty:
    empty_state(
        "lightbulb", "No alerts to explain",
        "Score some data first — open the <b>Live Demo</b> page, or run "
        "<code>python eval/run_pipeline.py</code> locally."
    )
    sidebar_footer()
    st.stop()

alerts["risk_band"] = relative_risk_bands(alerts["risk_score"]).values
t = get_theme()

# ---------------------------------------------------------------------------
# Alert picker
# ---------------------------------------------------------------------------
c1, c2 = st.columns([3, 1])
with c1:
    options = {
        f'{r["entity_id"]}  ·  {r["predicted_type"]}  ·  risk {r["risk_score"]:.0f}': i
        for i, r in alerts.head(200).iterrows()
    }
    picked = st.selectbox("Select an alert to explain", list(options.keys()))
with c2:
    st.write("")
    st.write("")
    if st.button("Jump to entity history →", use_container_width=True):
        st.session_state["investigate_entity"] = alerts.loc[options[picked], "entity_id"]
        st.switch_page("pages/3_Investigation.py")

row = alerts.loc[options[picked]]

metric_cards([
    ("Entity", row["entity_id"], row.get("entity_type") or ""),
    ("Predicted attack", row["predicted_type"], "classifier output"),
    ("Risk score", f"{row['risk_score']:.0f}", "/ 100"),
    ("Band", row["risk_band"], "relative to queue"),
])

render_html(
    f'<div class="dw-hint"><b>Alert summary:</b> {row.get("reason", "")}</div>'
)

# ---------------------------------------------------------------------------
# 1. Why was it flagged at all? — risk-score component breakdown
# ---------------------------------------------------------------------------
st.markdown("##### 1 · Why was this flagged at all?")
st.caption(
    "The risk score fuses four independent signals. Each bar is that signal's percentile "
    "against normal behaviour for this entity type, and the number in brackets is how "
    "much it contributed to the final score."
)

WEIGHTS = {"channel": 0.5, "seq_percentile": 0.2, "peak_percentile": 0.1, "iso_score": 0.2}
COMPONENTS = [
    ("channel_percentile", "channel", "Feature-channel deviation",
     "Largest single-feature deviation from this entity type's norm"),
    ("seq_percentile", "seq_percentile", "Sequence reconstruction (mean)",
     "How poorly the GRU reproduced the entity's recent event sequence"),
    ("peak_percentile", "peak_percentile", "Sequence reconstruction (peak)",
     "The worst single feature in that reconstruction"),
    ("iso_score", "iso_score", "Isolation Forest",
     "Independent tabular outlier score"),
]

available = [(col, wkey, label, desc) for col, wkey, label, desc in COMPONENTS
             if col in alerts.columns and pd.notna(row.get(col))]

if available:
    names, vals, contribs, descs = [], [], [], []
    for col, wkey, label, desc in available:
        v = float(row[col])
        v = v * 100 if col == "iso_score" and v <= 1 else v   # iso is stored 0-1
        names.append(label)
        vals.append(v)
        contribs.append(v * WEIGHTS[wkey] / 100)
        descs.append(desc)

    fig = go.Figure(go.Bar(
        x=vals, y=names, orientation="h",
        marker=dict(color=[t["accent"] if v >= 90 else t["high"] if v >= 70 else t["text_muted"]
                           for v in vals]),
        text=[f"{v:.0f}th pct  →  +{c:.1f} pts" for v, c in zip(vals, contribs)],
        textposition="outside",
        hovertext=descs, hoverinfo="text",
    ))
    fig.update_layout(height=260, xaxis_title="Percentile vs normal", yaxis_title="",
                      xaxis=dict(range=[0, 118]), showlegend=False)
    st.plotly_chart(plotly_theme(fig), use_container_width=True)

    top_signal = names[int(pd.Series(contribs).idxmax())]
    st.caption(f"Dominant signal: **{top_signal}**. "
               f"A bar near the 100th percentile means this event is more extreme on that "
               f"signal than almost all normal traffic for its entity type.")
else:
    st.info(
        "Component scores aren't stored for these alerts yet. Re-run "
        "`python db/connect.py` then `python eval/run_pipeline.py` to persist them."
    )

# ---------------------------------------------------------------------------
# 2. Why this attack type? — SHAP waterfall
# ---------------------------------------------------------------------------
st.markdown("##### 2 · Why this attack type?")
st.caption(
    "SHAP attributions from the classifier. Bars to the right pushed the decision toward "
    f"**{row['predicted_type']}**; bars to the left pushed against it."
)

shap_raw = row.get("shap_top")
if shap_raw and isinstance(shap_raw, str):
    try:
        shap_items = json.loads(shap_raw)
    except Exception:
        shap_items = []
else:
    shap_items = []

if shap_items:
    from models.features import FEATURE_LABELS
    labels = [FEATURE_LABELS.get(d["f"], d["f"].replace("_", " ")) for d in shap_items]
    vals = [d["s"] for d in shap_items]
    order = sorted(range(len(vals)), key=lambda i: abs(vals[i]))
    labels = [labels[i] for i in order]
    vals = [vals[i] for i in order]

    fig2 = go.Figure(go.Bar(
        x=vals, y=labels, orientation="h",
        marker=dict(color=[t["accent"] if v >= 0 else t["critical"] for v in vals]),
        text=[f"{v:+.3f}" for v in vals], textposition="outside",
    ))
    fig2.update_layout(height=max(240, 34 * len(labels)),
                       xaxis_title="SHAP contribution", yaxis_title="", showlegend=False)
    st.plotly_chart(plotly_theme(fig2), use_container_width=True)
else:
    st.info(
        "Per-alert SHAP values aren't stored for these alerts yet. Re-run "
        "`python db/connect.py` then `python eval/run_pipeline.py`."
    )

# ---------------------------------------------------------------------------
# 3. Counterfactual
# ---------------------------------------------------------------------------
st.markdown("##### 3 · What would make this benign?")
st.caption(
    "The conditions that, if reversed, would remove the evidence behind this alert — the "
    "question an analyst asks before closing a ticket."
)

cf = []
if row.get("channel_top_feature"):
    from explain.reason_strings import FEATURE_LABELS as _FL
    from models.features import FEATURE_LABELS as ML
    feat = row["channel_top_feature"]
    z = row.get("channel_z")
    label = ML.get(feat, feat.replace("_", " "))
    cf.append(f"**{label}** is the single largest deviation"
              + (f" ({z:.1f}σ from this entity type's norm)" if pd.notna(z) else "")
              + " — if it returned to normal, the dominant signal disappears.")

for d in shap_items[:2]:
    from models.features import FEATURE_LABELS as ML2
    if d["s"] > 0:
        cf.append(f"**{ML2.get(d['f'], d['f'])}** argued for `{row['predicted_type']}` "
                  f"(SHAP {d['s']:+.3f}); without it the classifier would likely choose "
                  f"a different type.")

if cf:
    for c in cf:
        st.markdown(f"- {c}")
else:
    st.caption("Not enough stored detail for a counterfactual on this alert.")

with st.expander("How to read this page"):
    st.markdown(
        "**Two different questions are being answered, by two different models.**\n\n"
        "*Was this anomalous?* is answered by the detector stack — the GRU autoencoder, "
        "the feature-channel scorer and the Isolation Forest. None of them ever saw an "
        "attack label; they only know what normal looks like.\n\n"
        "*Which attack is it?* is answered by a separate supervised classifier trained "
        "only on labelled anomalies. Its confidence is deliberately excluded from the risk "
        "score — it has no 'normal' class, so it will always name *some* attack, even for "
        "a benign event. Using it for ranking inflated scores for normal traffic; removing "
        "it improved PR-AUC from 0.220 to 0.369.\n\n"
        "This separation is why an alert can read *'high channel deviation, "
        "predicted device_spoofing'* — the first half is evidence, the second is a label "
        "for triage."
    )

sidebar_footer()
