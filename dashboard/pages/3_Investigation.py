import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import pandas as pd
import plotly.express as px
import streamlit as st

from dashboard.utils import (
    empty_state, hint, load_alerts, load_entity_events, load_entity_profiles,
    metric_cards, page_header, plotly_theme, render_html, risk_colors, setup_page,
    sidebar_footer,
)

setup_page("Investigation", icon="🔍")
page_header(
    "Entity Investigation",
    "Compare an entity's learned normal baseline against its recent / flagged activity.",
    icon="search",
)

profiles = load_entity_profiles()
alerts = load_alerts()

default_entity = st.session_state.get("investigate_entity", "")
entity_options = sorted(profiles["entity_id"].unique()) if not profiles.empty else []

entity_id = st.selectbox(
    "Select entity", options=[""] + entity_options,
    index=(entity_options.index(default_entity) + 1) if default_entity in entity_options else 0,
)
if not entity_id:
    typed = st.text_input(
        "...or type an entity_id directly",
        placeholder="e.g. usr_00430 — works for cold-start entities not in the dropdown",
    )
    entity_id = typed

if entity_id:
    prof_row = profiles[profiles["entity_id"] == entity_id]
    events = load_entity_events(entity_id)

    ent_alerts = alerts[alerts["entity_id"] == entity_id] if not alerts.empty else pd.DataFrame()

    metric_cards([
        ("Entity", entity_id, prof_row.iloc[0]["entity_type"] if not prof_row.empty else "cold-start"),
        ("Events on Record", f"{len(events):,}", None),
        ("Alerts", f"{len(ent_alerts):,}", None),
        ("Peak Risk", f"{ent_alerts['risk_score'].max():.0f}" if not ent_alerts.empty else "—", "/ 100"),
    ])

    hint(
        "The two panels below are the core of triage: <b>left</b> is what this entity "
        "normally does, <b>right</b> is what it just did. An alert is only interesting when "
        "the right side genuinely departs from the left."
    )

    if prof_row.empty:
        st.info("No learned profile for this entity yet — treated as a **cold-start** entity "
                "and scored against the entity-type population prior.")
    else:
        p = prof_row.iloc[0]
        left, right = st.columns(2)
        with left:
            st.markdown("##### Learned normal baseline")
            try:
                geos = ", ".join(json.loads(p["typical_geos"])[:3])
            except Exception:
                geos = "—"
            try:
                resources = ", ".join(json.loads(p["typical_resources"])[:5])
            except Exception:
                resources = "—"
            render_html(
                f'<div class="dw-card">'
                f'<div class="dw-card-meta">Entity type</div><b>{p["entity_type"]}</b><br>'
                f'<div class="dw-card-meta">Typical login hour</div>'
                f'<b>{p["login_hour_mean"]:.1f} ± {p["login_hour_std"]:.1f}</b><br>'
                f'<div class="dw-card-meta">Typical locations</div><b>{geos}</b><br>'
                f'<div class="dw-card-meta">Typical resources</div><b>{resources}</b><br>'
                f'<div class="dw-card-meta">Typical session length</div>'
                f'<b>{p["session_duration_mean"]:.0f}s</b><br>'
                f'<div class="dw-card-meta">Auth failure rate</div>'
                f'<b>{p["auth_failure_rate"]*100:.1f}%</b><br>'
                f'<div class="dw-card-meta">Sessions observed</div>'
                f'<b>{int(p["n_sessions_seen"])}</b></div>'
            )
        with right:
            st.markdown("##### Current / recent activity")
            if not events.empty:
                latest = events.iloc[0]
                auth_ok = (
                    '<span style="color:var(--dw-low);font-weight:700;">Success</span>'
                    if latest["auth_success"] else
                    '<span style="color:var(--dw-critical);font-weight:700;">Failed</span>'
                )
                render_html(
                    f'<div class="dw-card">'
                    f'<div class="dw-card-meta">Last seen</div><b>{latest["timestamp"]}</b><br>'
                    f'<div class="dw-card-meta">Last geo</div><b>{latest["geo_location"]}</b><br>'
                    f'<div class="dw-card-meta">Last resource</div>'
                    f'<b>{latest["resource_accessed"]}</b><br>'
                    f'<div class="dw-card-meta">Last auth</div>'
                    f'<b>{latest["auth_method"]} ({auth_ok})</b><br>'
                    f'<div class="dw-card-meta">Session length</div>'
                    f'<b>{latest["session_duration_sec"]}s</b></div>'
                )
            else:
                st.caption("No recent events found.")

    st.markdown("##### Alert history for this entity")
    if ent_alerts.empty:
        st.caption("No alerts on record for this entity.")
    else:
        st.dataframe(
            ent_alerts.sort_values("risk_score", ascending=False)[
                ["predicted_type", "risk_score", "reason", "created_at"]
            ],
            use_container_width=True, hide_index=True,
            column_config={
                "risk_score": st.column_config.ProgressColumn(
                    "Risk", min_value=0, max_value=100, format="%.0f"),
                "predicted_type": "Attack Type", "reason": "Why flagged",
                "created_at": "Detected",
            },
        )

    st.markdown("##### Event timeline")
    if not events.empty:
        ev = events.copy()
        ev["timestamp"] = pd.to_datetime(ev["timestamp"])
        ev["Status"] = ev["event_id"].isin(
            alerts["event_id"] if not alerts.empty else []
        ).map({True: "Flagged", False: "Normal"})
        fig = px.scatter(
            ev, x="timestamp", y="resource_accessed", color="Status",
            color_discrete_map={"Flagged": risk_colors()["Critical"],
                                "Normal": risk_colors()["Low"]},
            hover_data=["auth_method", "auth_success", "session_duration_sec"],
        )
        fig.update_traces(marker=dict(size=9, line=dict(width=0)))
        fig.update_layout(yaxis_title="Resource accessed", xaxis_title="", height=380)
        st.plotly_chart(plotly_theme(fig), use_container_width=True)
        with st.expander("Raw event log"):
            st.dataframe(ev.drop(columns=["Status"]), use_container_width=True, hide_index=True)
    else:
        st.caption("No event history to plot.")
else:
    empty_state(
        "search", "Pick an entity to investigate",
        "Choose from the dropdown above, or arrive here by clicking "
        "<b>View entity history</b> on any alert. You'll see the entity's learned normal "
        "baseline side by side with what it actually did — which is how you decide whether "
        "an alert is a real threat or just unusual-but-benign."
    )

sidebar_footer()
