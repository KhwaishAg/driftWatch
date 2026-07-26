import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import streamlit as st

from dashboard.live_demo import (
    generate_live_batch, get_live_entities, insert_batch_to_db,
    reveal_ground_truth, score_new_events,
)
from dashboard.utils import (
    alert_card_html, hint, icon_span, metric_cards, page_header, render_html, setup_page,
    sidebar_footer,
)

setup_page("Live Demo", icon="⚡")
page_header(
    "Live Demo — Generate + Detect",
    "Generates new synthetic access events against real entities, then runs the "
    "already-trained detection pipeline against them live. No models are retrained here.",
    icon="bolt",
)

if "live_batch" not in st.session_state:
    st.session_state["live_batch"] = None
if "live_results" not in st.session_state:
    st.session_state["live_results"] = None

hint(
    "This is the fastest way to see the whole system work. <b>Generate</b> writes fresh "
    "synthetic sessions — some benign, some attacks — into the live database. "
    "<b>Run Detection</b> scores them with the already-trained models. Ground truth is "
    "revealed afterwards so you can check the calls, but the pipeline never sees it."
)

st.markdown("##### ① Generate Data")
c1, c2, c3 = st.columns(3)
n_sessions = c1.slider("Sessions to generate", 10, 100, 30, 5)
anomaly_pct = c2.slider("Approx. anomaly %", 0, 50, 25, 5,
                        help="Higher than the real 4% base rate on purpose, so a demo run "
                             "reliably surfaces detections to look at.")
n_entities = c3.slider("Entities to draw from", 5, 40, 20, 5)

if st.button("Generate Data", type="primary", use_container_width=True):
    with st.spinner("Pulling entities from Postgres and generating synthetic sessions..."):
        entities = get_live_entities(n_entities)
        if not entities:
            st.error(
                "No entities found in entity_profiles. Run `python models/baseline_profile.py` "
                "locally first to populate entity profiles."
            )
        else:
            df, labels = generate_live_batch(entities, n_sessions, anomaly_pct)
            new_ids = insert_batch_to_db(df, labels)
            st.session_state["live_batch"] = new_ids
            st.session_state["live_results"] = None
            st.success(f"Generated and inserted {len(new_ids)} new events "
                       f"(entity_id examples: {', '.join(e.entity_id for e in entities[:3])}...)")

st.markdown("---")
st.markdown("##### ② Run Detection")

if not st.session_state["live_batch"]:
    st.info("Generate a batch first.")
else:
    st.write(f"Ready to score **{len(st.session_state['live_batch'])}** newly generated events.")
    if st.button("Run Detection", type="primary", use_container_width=True):
        with st.spinner("Scoring with baseline profiler + GRU sequence detector + classifier..."):
            results = score_new_events(st.session_state["live_batch"])
            st.session_state["live_results"] = results

results = st.session_state.get("live_results")
if results is not None and not results.empty:
    st.markdown("---")
    st.markdown("##### ③ Results")

    truth = reveal_ground_truth(results["event_id"].tolist())
    merged = results.merge(truth, on="event_id", how="left")
    merged["match"] = merged["predicted_type"] == merged["label"]

    n_true_anomaly = (merged["label"] != "normal").sum()
    metric_cards([
        ("Events Scored", f"{len(merged):,}", None),
        ("True Anomalies", f"{n_true_anomaly:,}", "injected in batch"),
        ("Type Matches", f"{merged['match'].sum():,}", "predicted == actual"),
        ("Critical Risk", f"{(merged['risk_score'] >= 80).sum():,}", "risk ≥ 80"),
    ])
    st.write("")

    # Single render call for all result cards — rendering them individually made this page
    # noticeably slow on every rerun (including theme switches).
    render_html("".join(
        alert_card_html(
            row["entity_id"], row["entity_type"], row["predicted_type"],
            row["risk_score"], row["risk_band"], row["reason"],
            prefix_icon=(
                icon_span("check_circle", "18px", filled=True, color="var(--dw-low)")
                if row["match"] else
                icon_span("cancel", "18px", filled=True, color="var(--dw-high)")
            ),
            actual=row["label"],
        )
        for _, row in merged.sort_values("risk_score", ascending=False).iterrows()
    ))

    hint(
        "The check mark means the predicted attack type matches ground truth; the cross "
        "means it doesn't. Ground truth is revealed here purely for this live demo's "
        "benefit — the detection pipeline never sees <code>label</code> during scoring, "
        "only afterward for display."
    )
elif results is not None:
    st.warning("No events were scored — check that entity_profiles and trained models exist.")

sidebar_footer()
