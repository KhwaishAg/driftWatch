import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import pandas as pd
import plotly.express as px
import streamlit as st

from dashboard.utils import (
    accent_scale, empty_state, hint, load_alerts, load_summary_stats, metric_cards,
    page_header, plotly_theme, relative_risk_bands, risk_colors, setup_page, sidebar_footer,
)

setup_page("Dashboard", icon="📊")
page_header("SOC Overview", "Live threat posture across all monitored entities", icon="bar_chart")

stats = load_summary_stats()
alerts = load_alerts()

if alerts.empty:
    empty_state(
        "inbox", "Nothing to show yet",
        "This page summarises the alert queue, so it needs scored data first. Open the "
        "<b>Live Demo</b> page to generate traffic and run detection, or run "
        "<code>python eval/run_pipeline.py</code> locally to score the full dataset."
    )
else:
    alerts["risk_band"] = relative_risk_bands(alerts["risk_score"]).values

    metric_cards([
        ("Total Events", f"{stats['total_events']:,}", "ingested"),
        ("Threats Detected", f"{len(alerts):,}", "in alert queue"),
        ("Critical Alerts", f"{(alerts['risk_band'] == 'Critical').sum():,}", "top decile of queue"),
        ("Average Risk", f"{alerts['risk_score'].mean():.1f}", "/ 100"),
    ])

    hint(
        "The alert queue is already the <b>top 1% of all events</b> by risk — the slice a real "
        "analyst would have time to review. Risk bands below are therefore <b>relative to the "
        "queue</b>, so 'Critical' means the top decile of what already made the cut."
    )

    left, right = st.columns(2)

    with left:
        st.markdown("##### Attack Type Distribution")
        st.caption("What the classifier thinks each alert resembles.")
        dist = alerts["predicted_type"].value_counts().reset_index()
        dist.columns = ["attack_type", "count"]
        fig = px.bar(dist, x="attack_type", y="count", color="count",
                     color_continuous_scale=accent_scale())
        fig.update_layout(showlegend=False, coloraxis_showscale=False,
                          xaxis_title="", yaxis_title="Alerts", height=360)
        st.plotly_chart(plotly_theme(fig), use_container_width=True)

    with right:
        st.markdown("##### Risk Band Breakdown")
        st.caption("A healthy queue is a pyramid — a few critical, many low.")
        band_counts = alerts["risk_band"].value_counts().reindex(
            ["Critical", "High", "Medium", "Low"]).fillna(0).reset_index()
        band_counts.columns = ["band", "count"]
        fig2 = px.pie(band_counts, names="band", values="count", hole=0.58,
                      color="band", color_discrete_map=risk_colors())
        fig2.update_traces(textposition="inside", textinfo="percent",
                           insidetextfont=dict(size=13))
        fig2.update_layout(
            height=360, showlegend=True,
            legend=dict(orientation="h", yanchor="bottom", y=-0.16, xanchor="center", x=0.5),
        )
        st.plotly_chart(plotly_theme(fig2), use_container_width=True)

    st.markdown("##### Alert Volume Over Time")
    st.caption(
        "Alerts per day, split by attack type. Volume is what matters here — plotting "
        "*average risk* would be flat by construction, since every alert in this queue is "
        "already in the top 1% by score."
    )
    if "timestamp" in alerts.columns and alerts["timestamp"].notna().any():
        ts = alerts.dropna(subset=["timestamp"]).copy()
        ts["timestamp"] = pd.to_datetime(ts["timestamp"])
        ts["day"] = ts["timestamp"].dt.date
        daily = (ts.groupby(["day", "predicted_type"])
                   .size().reset_index(name="alerts"))
        fig3 = px.bar(daily, x="day", y="alerts", color="predicted_type",
                      barmode="stack")
        fig3.update_layout(
            yaxis_title="Alerts", xaxis_title="", height=340,
            legend=dict(orientation="h", yanchor="bottom", y=-0.28,
                        xanchor="center", x=0.5, title=None),
        )
        st.plotly_chart(plotly_theme(fig3), use_container_width=True)

        peak = daily.groupby("day")["alerts"].sum()
        if len(peak) > 1:
            busiest = peak.idxmax()
            st.caption(
                f"Busiest day: **{busiest}** with **{peak.max()} alerts** "
                f"(median {peak.median():.0f}/day). Days well above the median are where "
                f"an analyst should look first."
            )
    else:
        st.caption("No timestamped alerts to chart yet.")

    st.markdown("##### Recent Detections")
    st.caption("Newest alerts first. Open **Alerts** for the full ranked queue and filters.")
    show_cols = [c for c in ["entity_id", "entity_type", "predicted_type", "risk_score",
                             "risk_band", "reason"] if c in alerts.columns]
    st.dataframe(
        alerts.sort_values("created_at", ascending=False)[show_cols].head(25),
        use_container_width=True, hide_index=True,
        column_config={
            "risk_score": st.column_config.ProgressColumn(
                "Risk", min_value=0, max_value=100, format="%.0f"),
            "entity_id": "Entity", "entity_type": "Type",
            "predicted_type": "Attack Type", "risk_band": "Band", "reason": "Why flagged",
        },
    )

sidebar_footer()
