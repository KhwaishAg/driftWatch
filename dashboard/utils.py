"""Shared helpers for every dashboard page: DB access, cached queries, UI components.

Visual tokens and theming live in dashboard/theme.py — this module is about data access
and the reusable HTML components built on top of those tokens.
"""
import os
import sys

import pandas as pd
import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dashboard.theme import (  # noqa: E402,F401  (re-exported for pages)
    accent_scale, apply_theme, get_theme, is_dark, plotly_theme, risk_colors, theme_toggle,
)

PAGES = [
    ("app.py", "home", "Home", "Overview and how it works"),
    ("pages/1_Dashboard.py", "bar_chart", "Dashboard", "SOC threat posture"),
    ("pages/2_Alerts.py", "warning", "Alerts", "Ranked alert queue"),
    ("pages/3_Investigation.py", "search", "Investigation", "Entity drill-down"),
    ("pages/4_Analytics.py", "trending_up", "Analytics", "Model evaluation"),
    ("pages/5_Generator.py", "bolt", "Live Demo", "Generate and detect"),
    ("pages/6_Explain.py", "lightbulb", "Explain", "Per-alert attribution"),
]


# ---------------------------------------------------------------------------
# Page setup — every page calls setup_page() first
# ---------------------------------------------------------------------------

def setup_page(title: str, icon: str = "🛡️", show_nav: bool = True):
    st.set_page_config(page_title=f"Driftwatch — {title}", page_icon=icon,
                       layout="wide", initial_sidebar_state="collapsed")
    apply_theme()
    if show_nav:
        top_nav()


def top_nav():
    """Horizontal product nav across the top, replacing Streamlit's sidebar page list.

    Streamlit's built-in navigation only renders in the sidebar, so it's hidden via CSS
    (see .dw-hide-sidebar-nav in theme.py) and rebuilt here with st.page_link, which is
    available across Streamlit versions and keeps real client-side routing.
    """
    # Investigation is the longest label — give the nav columns enough room that it doesn't
    # get clipped, and keep the brand/toggle columns fixed.
    cols = st.columns([1.75, 0.9, 1.05, 0.9, 1.25, 1.05, 1.1, 0.95, 0.85])

    with cols[0]:
        render_html(
            '<div class="dw-brand">'
            '<span class="dw-brand-mark material-symbols-outlined dw-icon-fill">shield</span>'
            '<div><div class="dw-brand-name">Driftwatch</div>'
            '<div class="dw-brand-tag">Behavioral Detection</div></div></div>'
        )

    for col, (path, icon, label, _desc) in zip(cols[1:], PAGES):
        with col:
            st.page_link(path, label=label, icon=f":material/{icon}:", use_container_width=True)

    with cols[-1]:
        theme_toggle(location="inline")

    render_html('<div class="dw-nav-rule"></div>')


def sidebar_footer(show_theme_toggle: bool = False):
    """Footer credits. The theme toggle now lives in the top nav, so it's off by default."""
    st.sidebar.markdown("---")
    if show_theme_toggle:
        theme_toggle()
    st.sidebar.caption("Driftwatch — Honeywell Hackathon")
    st.sidebar.caption("Behavioral anomaly detection over synthetic access logs")


# ---------------------------------------------------------------------------
# HTML components
# ---------------------------------------------------------------------------

def render_html(html: str):
    """Render raw HTML safely. Every custom HTML block in this app goes through here.

    Two failure modes are handled:
      1. st.markdown() runs the string through a Markdown parser first, and Markdown treats
         any line indented 4+ spaces as a code block — so indented multi-line HTML literals
         get dumped to the page as visible source instead of rendering.
      2. st.html() (Streamlit >= 1.33) bypasses Markdown entirely and is the correct API,
         but isn't available on older versions.
    """
    collapsed = " ".join(line.strip() for line in html.splitlines() if line.strip())
    if hasattr(st, "html"):
        st.html(collapsed)
    else:
        st.markdown(collapsed, unsafe_allow_html=True)


def icon_span(name: str, size: str = "20px", filled: bool = False, color: str = None) -> str:
    """A Material Symbols icon as an inline HTML span, for use inside custom render_html()
    blocks (st.page_link/st.button take a plain :material/name: string instead — see
    top_nav() and theme_toggle()). `name` is a Material Symbols icon name, e.g. "home"."""
    cls = "material-symbols-outlined dw-icon-fill" if filled else "material-symbols-outlined"
    style = f"font-size:{size};" + (f"color:{color};" if color else "")
    return f'<span class="{cls}" style="{style}">{name}</span>'


def page_header(title: str, subtitle: str = "", icon: str = "shield"):
    sub = f'<p class="dw-subtitle">{subtitle}</p>' if subtitle else ""
    render_html(
        f'<div class="dw-header"><div class="dw-icon">{icon_span(icon, "28px")}</div>'
        f'<div><p class="dw-title">{title}</p>{sub}</div></div>'
    )


def metric_cards(items):
    """items: list of (label, value, sub_text_or_None) tuples, rendered as a card row."""
    cards = "".join(
        f'<div class="dw-metric">'
        f'<div class="dw-metric-label">{label}</div>'
        f'<div class="dw-metric-value">{value}</div>'
        + (f'<div class="dw-metric-sub">{sub}</div>' if sub else "")
        + "</div>"
        for label, value, sub in items
    )
    render_html(f'<div class="dw-metric-row">{cards}</div>')


def badge_html(band: str) -> str:
    color = risk_colors().get(band, "#8b98a8")
    return f'<span class="dw-badge" style="background:{color};">{band}</span>'


def hint(text: str):
    """Inline guidance callout — used to explain what a page is for and how to read it."""
    render_html(f'<div class="dw-hint">{text}</div>')


def alert_card_html(entity_id, entity_type, predicted_type, risk_score, band,
                    reason, prefix_icon="", actual=None) -> str:
    """Build one alert card's HTML *without* rendering it.

    Returned strings are meant to be joined and passed to render_html in a single call.
    Rendering cards one-by-one costs a separate Streamlit element per card, which is what
    made the Alerts and Live Demo pages feel sluggish (150 and 64 elements respectively on
    every rerun, including every theme switch). Batching collapses that to one element.
    """
    actual_html = ""
    if actual is not None:
        color = "var(--dw-text-muted)" if actual == "normal" else "var(--dw-critical)"
        actual_html = (
            f'<span class="dw-card-meta">· actual</span>'
            f'<span style="color:{color};font-weight:600;">{actual}</span>'
        )
    icon_html = prefix_icon or ""  # caller passes a ready-made icon_span() string, if any
    pred_label = '<span class="dw-card-meta">predicted</span>' if actual is not None else ""
    return (
        f'<div class="dw-card">'
        f'<div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap;">'
        f'{icon_html}'
        f'<span class="dw-card-title">{entity_id}</span>'
        f'<span class="dw-card-meta">{entity_type or ""}</span>'
        f'<span class="dw-card-meta">·</span>'
        f'{pred_label}'
        f'<span style="color:var(--dw-accent);font-weight:600;font-size:.9rem;">'
        f'{predicted_type}</span>'
        f'{actual_html}'
        f'<span style="margin-left:auto;display:flex;align-items:center;gap:10px;">'
        f'<span style="font-family:\'JetBrains Mono\',monospace;font-weight:600;'
        f'color:var(--dw-text);">{risk_score:.0f}</span>'
        f'{badge_html(band)}</span></div>'
        f'<div class="dw-card-reason">{reason or ""}</div></div>'
    )


def empty_state(icon: str, title: str, body: str):
    render_html(
        f'<div class="dw-empty"><div class="dw-empty-icon">{icon_span(icon, "40px")}</div>'
        f'<div class="dw-empty-title">{title}</div>'
        f'<div class="dw-empty-body">{body}</div></div>'
    )


def steps(items):
    """items: list of (title, body) — renders a numbered how-it-works row."""
    blocks = "".join(
        f'<div class="dw-step"><div class="dw-step-num">{i+1}</div>'
        f'<div class="dw-step-title">{title}</div>'
        f'<div class="dw-step-body">{body}</div></div>'
        for i, (title, body) in enumerate(items)
    )
    render_html(f'<div class="dw-steps">{blocks}</div>')


# ---------------------------------------------------------------------------
# Data access
# ---------------------------------------------------------------------------

@st.cache_resource
def get_db_engine():
    from db.connect import get_engine
    return get_engine()


def run_query(sql: str, params: dict = None) -> pd.DataFrame:
    from sqlalchemy import text
    engine = get_db_engine()
    with engine.connect() as conn:
        return pd.read_sql(text(sql), conn, params=params or {})


def db_healthy() -> tuple:
    """Returns (ok: bool, message: str)."""
    try:
        from sqlalchemy import text
        engine = get_db_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True, "connected"
    except Exception as e:
        return False, str(e)


@st.cache_data(ttl=30)
def load_alerts() -> pd.DataFrame:
    try:
        return run_query("""
            SELECT a.*, r.entity_type, r.timestamp
            FROM alerts a
            LEFT JOIN raw_events r ON a.event_id = r.event_id
            ORDER BY a.risk_score DESC
        """)
    except Exception as e:
        st.session_state["_db_error"] = str(e)
        return pd.DataFrame()


@st.cache_data(ttl=60)
def load_entity_profiles() -> pd.DataFrame:
    try:
        return run_query("SELECT * FROM entity_profiles")
    except Exception:
        return pd.DataFrame()


@st.cache_data(ttl=60)
def load_entity_events(entity_id: str, limit: int = 200) -> pd.DataFrame:
    try:
        return run_query(
            "SELECT * FROM raw_events WHERE entity_id = :eid ORDER BY timestamp DESC LIMIT :lim",
            {"eid": entity_id, "lim": limit},
        )
    except Exception:
        return pd.DataFrame()


@st.cache_data(ttl=30)
def load_summary_stats() -> dict:
    try:
        total_events = run_query("SELECT count(*) AS n FROM raw_events")["n"].iloc[0]
        total_alerts = run_query("SELECT count(*) AS n FROM alerts")["n"].iloc[0]
        avg_risk = run_query("SELECT avg(risk_score) AS v FROM alerts")["v"].iloc[0]
        entities = run_query("SELECT count(*) AS n FROM entity_profiles")["n"].iloc[0]
        return {
            "total_events": int(total_events),
            "total_alerts": int(total_alerts),
            "avg_risk": float(avg_risk) if avg_risk is not None else 0.0,
            "entities": int(entities),
        }
    except Exception:
        return {"total_events": 0, "total_alerts": 0, "avg_risk": 0.0, "entities": 0}


# ---------------------------------------------------------------------------
# Risk banding
# ---------------------------------------------------------------------------

def risk_band(score: float) -> str:
    """Absolute band — for scoring a single event in isolation (e.g. the live demo, where
    there is no queue to rank against)."""
    if score >= 80:
        return "Critical"
    if score >= 60:
        return "High"
    if score >= 40:
        return "Medium"
    return "Low"


def relative_risk_bands(scores) -> pd.Series:
    """Rank-based bands *within the current alert queue*.

    Absolute thresholds are useless on the alert queue: the queue is by construction the
    top ~1% of events by risk, so every member scores high (measured: all 363 alerts fell
    between 80.3 and 92.0, sd 1.9 — an absolute Critical>=80 cut labelled 100% of the queue
    "Critical", giving an analyst no triage signal at all).

    Banding by percentile *within* the queue restores that signal, and it tracks reality:
    on the current run, precision rises monotonically from 49.7% (Low) to 78.4% (Critical),
    so working the queue top-down genuinely surfaces true threats sooner.
    """
    pct = pd.Series(scores).rank(pct=True) * 100
    return pct.map(
        lambda p: "Critical" if p >= 90 else "High" if p >= 70 else "Medium" if p >= 40 else "Low"
    )


def clear_all_caches():
    load_alerts.clear()
    load_entity_profiles.clear()
    load_entity_events.clear()
    load_summary_stats.clear()
