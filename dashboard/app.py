import os
import sys

# Streamlit only puts this file's own directory (dashboard/) on sys.path, not the repo
# root, so the top-level `db` and `models` packages can't be found without this.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import streamlit as st

from dashboard.utils import (
    db_healthy, empty_state, hint, icon_span, load_summary_stats, metric_cards, render_html,
    setup_page, sidebar_footer, steps,
)

setup_page("Home", icon="🛡️")

# ---------------------------------------------------------------------------
# Hero
# ---------------------------------------------------------------------------

render_html(
    '<div class="dw-hero">'
    '<span class="dw-pill">No attack labels needed</span>'
    '<h1>Most breaches don’t look like break-ins — they look like logins.</h1>'
    '<p>Driftwatch learns the rhythm of every user, service account and device — login hours, '
    'locations, resources touched, session length, device fingerprint — then catches the '
    'moment that rhythm breaks. It classifies the deviation across seven attack patterns, from '
    'credential stuffing to lateral movement, and tells an analyst exactly which signal fired '
    'and <em>why</em>, in near real time.</p>'
    '</div>'
)

# ---------------------------------------------------------------------------
# Live system state
# ---------------------------------------------------------------------------

ok, msg = db_healthy()

if ok:
    stats = load_summary_stats()
    metric_cards([
        ("Events Monitored", f"{stats['total_events']:,}", "synthetic access logs"),
        ("Entities Profiled", f"{stats['entities']:,}", "users · services · devices"),
        ("Alerts in Queue", f"{stats['total_alerts']:,}", "top 1% analyst budget"),
        ("Avg Alert Risk", f"{stats['avg_risk']:.1f}", "/ 100"),
    ])
    if stats["total_alerts"] == 0:
        st.write("")
        empty_state(
            "inbox", "No alerts scored yet",
            "The database is connected but the detection pipeline hasn't been run. "
            "Head to <b>Live Demo</b> to generate traffic and watch it get detected, or run "
            "<code>python eval/run_pipeline.py</code> locally to score the full dataset."
        )
else:
    metric_cards([("Database", "● offline", "check connection")])
    st.error(f"Cannot reach the database: {msg}")
    st.caption(
        "Set `DATABASE_URL` in `.env` locally, or in Streamlit Cloud under "
        "Settings → Secrets, then reload."
    )

st.write("")

# ---------------------------------------------------------------------------
# How it works
# ---------------------------------------------------------------------------

st.markdown("### How it works")
hint(
    "Driftwatch is <b>semi-supervised</b>: the detector is trained only on normal behaviour, "
    "so it never needs labelled attacks to work — which is exactly the situation real security "
    "teams are in, where intrusions are a tiny fraction of a percent of traffic."
)

steps([
    ("Profile what's normal",
     "Every entity gets a behavioural baseline — typical login hours, locations, resources, "
     "session lengths, device fingerprint. New entities fall back to a population prior so "
     "they're still scorable from day one."),
    ("Detect deviations",
     "A GRU autoencoder reads each entity's recent event sequence and tries to reconstruct it. "
     "Behaviour that doesn't fit the learned rhythm reconstructs badly — that error is the "
     "anomaly score."),
    ("Classify the attack",
     "A gradient-boosted classifier decides which of seven attack patterns the deviation "
     "most resembles, so an analyst sees 'lateral movement', not just 'anomalous'."),
    ("Explain the alert",
     "SHAP attributions are turned into plain language — 'flagged due to impossible travel "
     "speed + new device fingerprint' — so the analyst can judge it in seconds."),
])

st.write("")

# ---------------------------------------------------------------------------
# Where to go
# ---------------------------------------------------------------------------

st.markdown("### Where to start")

c1, c2, c3 = st.columns(3)
with c1:
    render_html(
        f'<div class="dw-card dw-card-cta"><div class="dw-card-title">'
        f'{icon_span("bolt", "19px")} Live Demo</div>'
        '<div class="dw-card-reason">Best first stop. Generate fresh traffic with injected '
        'attacks and watch detection run — about ten seconds.</div></div>'
    )
    if st.button("Open Live Demo", use_container_width=True, type="primary"):
        st.switch_page("pages/5_Generator.py")
with c2:
    render_html(
        f'<div class="dw-card dw-card-cta"><div class="dw-card-title">'
        f'{icon_span("warning", "19px")} Alert Queue</div>'
        '<div class="dw-card-reason">The analyst view: alerts ranked by risk, each with the '
        'features that triggered it and a drill-down into the entity\'s history.</div></div>'
    )
    if st.button("Open Alerts", use_container_width=True):
        st.switch_page("pages/2_Alerts.py")
with c3:
    render_html(
        f'<div class="dw-card dw-card-cta"><div class="dw-card-title">'
        f'{icon_span("trending_up", "19px")} Analytics</div>'
        '<div class="dw-card-reason">How well it actually performs — PR-AUC, false positive '
        'rate at a realistic alert budget, and honest limitations.</div></div>'
    )
    if st.button("Open Analytics", use_container_width=True):
        st.switch_page("pages/4_Analytics.py")

st.write("")
st.markdown("### The problem this solves")

left, right = st.columns([3, 2])
with left:
    st.markdown(
        "Traditional security relies on **signatures** — known malware hashes, fixed rules. "
        "That works until an attacker does something new, or moves slowly enough to look "
        "boring. Behavioural detection asks a different question: *is this normal for this "
        "particular entity?*\n\n"
        "The hard part isn't spotting an obvious attack. It's that a naive rule engine drowns "
        "analysts in false alarms. On this dataset, a single-feature rule for low-and-slow "
        "exfiltration fires on **21.7% of completely benign traffic** — 25,332 false positives "
        "to catch 521 real events. Nobody can work that queue.\n\n"
        "Driftwatch is built around that constraint: everything is evaluated at a realistic "
        "**top-1% alert budget**, because an alert nobody has time to read isn't a detection."
    )
with right:
    render_html(
        '<div class="dw-card">'
        '<div class="dw-card-title">Five hard problems, handled</div>'
        '<div class="dw-card-reason" style="font-style:normal;">'
        '<b>Sequential data</b> — events over time, not snapshots<br><br>'
        '<b>Extreme imbalance</b> — semi-supervised, no attack labels needed<br><br>'
        '<b>Concept drift</b> — decaying baselines absorb legitimate change<br><br>'
        '<b>Explainability</b> — per-alert feature attribution<br><br>'
        '<b>Cold start</b> — population priors score brand-new entities'
        '</div></div>'
    )

sidebar_footer()
