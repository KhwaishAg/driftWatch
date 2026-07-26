import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import streamlit as st

from dashboard.utils import (
    alert_card_html, empty_state, hint, load_alerts, metric_cards, page_header,
    relative_risk_bands, render_html, setup_page, sidebar_footer,
)

setup_page("Alerts", icon="🚨")
page_header(
    "Alert Queue",
    "The top-1% analyst alert budget, ranked by risk. Work it top-down.",
    icon="warning",
)

alerts = load_alerts()

if alerts.empty:
    empty_state(
        "inbox", "No alerts in the queue",
        "Nothing has been scored yet. Open the <b>Live Demo</b> page to generate traffic "
        "and run detection, or run <code>python eval/run_pipeline.py</code> locally."
    )
else:
    # Bands are computed relative to the queue — see relative_risk_bands() for why absolute
    # thresholds are meaningless here.
    alerts["risk_band"] = relative_risk_bands(alerts["risk_score"]).values

    with st.expander("Filters", expanded=True):
        f1, f2, f3 = st.columns([2, 2, 2])
        types = sorted(alerts["predicted_type"].dropna().unique())
        bands = ["Critical", "High", "Medium", "Low"]
        with f1:
            selected_types = st.multiselect("Attack type", types, default=types)
        with f2:
            selected_bands = st.multiselect("Risk band", bands, default=bands)
        with f3:
            search = st.text_input("Search entity", placeholder="e.g. usr_00430")

        f4, f5 = st.columns([3, 1])
        with f4:
            show_pct = st.slider(
                "Show top % of the queue", 5, 100, 100, 5,
                help="Narrows the view within the existing top-1% budget. The budget itself "
                     "is set in eval/run_pipeline.py (--budget)."
            )
        with f5:
            view_mode = st.radio("View", ["Cards", "Table"], horizontal=True)

    n_show = max(1, int(len(alerts) * show_pct / 100))
    filtered = alerts.nlargest(n_show, "risk_score")
    filtered = filtered[
        filtered["predicted_type"].isin(selected_types) & filtered["risk_band"].isin(selected_bands)
    ]
    if search:
        filtered = filtered[filtered["entity_id"].str.contains(search, case=False, na=False)]

    metric_cards([
        ("Showing", f"{len(filtered):,}", f"of {len(alerts):,} in queue"),
        ("Critical", f"{(filtered['risk_band'] == 'Critical').sum():,}", "top decile"),
        ("High", f"{(filtered['risk_band'] == 'High').sum():,}", None),
        ("Avg Risk", f"{filtered['risk_score'].mean():.1f}" if len(filtered) else "—", "/ 100"),
    ])

    hint(
        "Each alert shows <b>why</b> it fired — the features that contributed most, in plain "
        "language. Expand <b>Investigate</b> to see the raw scores, or jump to the entity's "
        "full history to judge whether the behaviour is genuinely new."
    )

    if filtered.empty:
        empty_state("search", "No alerts match these filters",
                    "Try widening the risk bands or clearing the entity search in the sidebar.")
    elif view_mode == "Table":
        st.dataframe(
            filtered[["entity_id", "entity_type", "predicted_type", "risk_score",
                      "risk_band", "reason"]],
            use_container_width=True, hide_index=True,
            column_config={
                "risk_score": st.column_config.ProgressColumn(
                    "Risk", min_value=0, max_value=100, format="%.0f"),
                "entity_id": "Entity", "entity_type": "Type",
                "predicted_type": "Attack Type", "risk_band": "Band", "reason": "Why flagged",
            },
        )
    else:
        PAGE_SIZE = 40
        total = len(filtered)
        n_pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
        page_num = 1
        if n_pages > 1:
            page_num = st.number_input(
                f"Page (1–{n_pages}, {PAGE_SIZE} alerts each)",
                min_value=1, max_value=n_pages, value=1, step=1,
            )
        start = (int(page_num) - 1) * PAGE_SIZE
        page_rows = filtered.iloc[start:start + PAGE_SIZE]

        # One render call for the whole page of cards — see alert_card_html() for why.
        render_html("".join(
            alert_card_html(
                r["entity_id"], r.get("entity_type"), r["predicted_type"],
                r["risk_score"], r["risk_band"], r.get("reason"),
            )
            for _, r in page_rows.iterrows()
        ))

        st.caption(f"Showing {start + 1}–{min(start + PAGE_SIZE, total)} of {total:,}")

        with st.expander("Inspect a specific alert"):
            options = {
                f'{r["entity_id"]} · {r["predicted_type"]} · risk {r["risk_score"]:.0f}':
                    r for _, r in page_rows.iterrows()
            }
            picked = st.selectbox("Alert", list(options.keys()))
            row = options[picked]
            c1, c2 = st.columns(2)
            c1.write(f"**Entity:** {row['entity_id']}")
            c1.write(f"**Event ID:** {row.get('event_id')}")
            c1.write(f"**Detected:** {row.get('created_at')}")
            if row.get("anomaly_score") is not None:
                c2.write(f"**Reconstruction error:** {row['anomaly_score']:.3f}")
                c2.caption("How badly the sequence model failed to reproduce this event from "
                           "the entity's normal pattern. Higher = more unusual.")
            c2.write(f"**Risk score:** {row['risk_score']:.1f} / 100")
            c2.write(f"**Band:** {row['risk_band']}")
            if st.button("View entity history →", key="hist_selected"):
                st.session_state["investigate_entity"] = row["entity_id"]
                st.switch_page("pages/3_Investigation.py")

sidebar_footer()
