
"""
Driftwatch design system — tokens, light/dark theming, and reusable UI components.

Why this exists as its own module:

Streamlit's built-in theming (.streamlit/config.toml) is resolved once at server start, so
it cannot express a runtime light/dark toggle. The workaround is to define every colour as
a CSS custom property, emit the whole token set inside a <style> block on each rerun based
on session state, and override Streamlit's own widget colours so the built-in controls
(sliders, selects, tables, expanders) follow the active theme instead of fighting it.

Everything visual in the app resolves through the tokens below — no page hardcodes a hex
value. That means adding a third theme later is a matter of adding one dict.
"""
import streamlit as st

# ---------------------------------------------------------------------------
# Design tokens
# ---------------------------------------------------------------------------

ACCENT = "#4f46e5"          # shared brand accent — indigo, not the teal/green almost every
                            # other SOC/analytics dashboard defaults to. Tuned to pass
                            # contrast on both themes, same as the token it replaces.
ACCENT_DARK_MODE = "#818cf8"

DARK = {
    "bg": "#0b0f19",
    "surface": "#131a29",
    "surface_2": "#182131",
    "surface_hover": "#1c2637",
    "border": "#232c3d",
    "border_strong": "#2e3a4f",
    "text": "#e8eef5",
    "text_muted": "#94a3b5",
    "text_faint": "#6b7889",
    "accent": ACCENT_DARK_MODE,
    "accent_soft": "rgba(129,140,248,0.16)",
    "accent_border": "rgba(129,140,248,0.32)",
    "critical": "#ff4757",
    "high": "#ffa502",
    "medium": "#ffd32a",
    "low": "#2ed573",
    "shadow": "0 1px 3px rgba(0,0,0,0.4)",
    "shadow_lg": "0 8px 24px rgba(0,0,0,0.5)",
    "chart_grid": "#1e2635",
}

LIGHT = {
    "bg": "#f7f9fc",
    "surface": "#ffffff",
    "surface_2": "#f1f5f9",
    "surface_hover": "#eef2f7",
    "border": "#e2e8f0",
    "border_strong": "#cbd5e1",
    "text": "#0f172a",
    "text_muted": "#5b6b80",
    "text_faint": "#8496aa",
    "accent": ACCENT,
    "accent_soft": "rgba(79,70,229,0.10)",
    "accent_border": "rgba(79,70,229,0.32)",
    "critical": "#e0334a",
    "high": "#d97706",
    "medium": "#ca9a04",
    "low": "#15a34a",
    "shadow": "0 1px 2px rgba(15,23,42,0.06)",
    "shadow_lg": "0 8px 24px rgba(15,23,42,0.10)",
    "chart_grid": "#e8edf3",
}

THEMES = {"dark": DARK, "light": LIGHT}


def get_theme_name() -> str:
    return st.session_state.get("dw_theme", "dark")


def get_theme() -> dict:
    return THEMES[get_theme_name()]


def is_dark() -> bool:
    return get_theme_name() == "dark"


def risk_colors() -> dict:
    t = get_theme()
    return {"Critical": t["critical"], "High": t["high"], "Medium": t["medium"], "Low": t["low"]}


# ---------------------------------------------------------------------------
# CSS
# ---------------------------------------------------------------------------

def _build_css(t: dict, dark: bool) -> str:
    # Streamlit renders its own widgets with baked-in colours from config.toml. In light
    # mode those stay dark unless explicitly overridden, so the blocks below re-point
    # Streamlit's internal surfaces at our tokens.
    return f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@500;600&display=swap');
@import url('https://fonts.googleapis.com/css2?family=Material+Symbols+Outlined:opsz,wght,FILL,GRAD@20..48,100..700,0..1,0');

/* Icon system: Material Symbols (Google's outline icon font) instead of emoji — emoji
   render as tiny cartoon pictures at inconsistent sizes/styles across OSes, which is what
   made the original nav look unpolished. font-variation-settings controls fill/weight/optical
   size on the variable font; 'FILL' 1 gives the small brand-mark/toggle icons a bit more
   presence without touching the outline-style nav/header icons. */
.material-symbols-outlined {{
    font-family: 'Material Symbols Outlined';
    font-weight: normal;
    font-style: normal;
    line-height: 1;
    letter-spacing: normal;
    text-transform: none;
    white-space: nowrap;
    word-wrap: normal;
    direction: ltr;
    display: inline-block;
    vertical-align: middle;
    font-variation-settings: 'FILL' 0, 'wght' 500, 'GRAD' 0, 'opsz' 24;
}}
.material-symbols-outlined.dw-icon-fill {{ font-variation-settings: 'FILL' 1, 'wght' 500, 'GRAD' 0, 'opsz' 24; }}

:root {{
    --dw-bg: {t['bg']};
    --dw-surface: {t['surface']};
    --dw-surface-2: {t['surface_2']};
    --dw-surface-hover: {t['surface_hover']};
    --dw-border: {t['border']};
    --dw-border-strong: {t['border_strong']};
    --dw-text: {t['text']};
    --dw-text-muted: {t['text_muted']};
    --dw-text-faint: {t['text_faint']};
    --dw-accent: {t['accent']};
    --dw-accent-soft: {t['accent_soft']};
    --dw-accent-border: {t['accent_border']};
    --dw-critical: {t['critical']};
    --dw-high: {t['high']};
    --dw-medium: {t['medium']};
    --dw-low: {t['low']};
    --dw-shadow: {t['shadow']};
    --dw-shadow-lg: {t['shadow_lg']};
    --dw-radius: 12px;
}}

/* ---- base ---- */
html, body, [class*="css"], .stApp {{
    font-family: 'Inter', -apple-system, sans-serif;
}}
.stApp {{ background: var(--dw-bg); color: var(--dw-text); }}
/* Full-bleed layout: Streamlit caps the content column by default, which leaves large dead
   margins on wide monitors. Use the whole viewport with comfortable gutters instead. */
.block-container {{
    padding-top: 1.6rem;
    padding-bottom: 4rem;
    padding-left: 3rem;
    padding-right: 3rem;
    max-width: 100% !important;
}}
@media (max-width: 900px) {{
    .block-container {{ padding-left: 1.2rem; padding-right: 1.2rem; }}
}}

h1, h2, h3, h4, h5, h6 {{ color: var(--dw-text) !important; letter-spacing: -0.01em; }}
p, span, label, li {{ color: var(--dw-text); }}
small, .stCaption, [data-testid="stCaptionContainer"] {{ color: var(--dw-text-muted) !important; }}
hr {{ border-color: var(--dw-border); }}
a {{ color: var(--dw-accent); }}

/* ---- streamlit chrome ---- */
[data-testid="stHeader"] {{ background: transparent; }}
section[data-testid="stSidebar"] {{
    background: var(--dw-surface);
    border-right: 1px solid var(--dw-border);
}}
section[data-testid="stSidebar"] * {{ color: var(--dw-text); }}
section[data-testid="stSidebar"] .stCaption {{ color: var(--dw-text-muted) !important; }}

/* widgets */
/* Descendant selectors (not just direct-child `> div`) — BaseWeb nests the value display
   a couple of divs deep, so `> div` missed it and selectboxes kept Streamlit's own dark
   default in light mode (dark text on a dark box = illegible, same failure shape as the
   expander header above). */
.stTextInput input, .stNumberInput input, .stTextArea textarea,
[data-baseweb="select"], [data-baseweb="select"] div,
[data-baseweb="input"], [data-baseweb="input"] div {{
    background: var(--dw-surface-2) !important;
    color: var(--dw-text) !important;
    border-color: var(--dw-border) !important;
}}
[data-baseweb="select"] svg {{ fill: var(--dw-text-muted) !important; }}
/* Multiselect's hidden autosize search-input sits in a `position: absolute` wrapper div
   parked at the very start of the tag row (BaseWeb positions it there until the user types).
   The broad `[data-baseweb="select"] div` rule above (needed to fix the selectbox background)
   made that wrapper opaque too, so it painted an 18px `var(--dw-surface-2)` block directly
   over the first tag's left edge — visually eating the first 2 characters of its label
   ("brute_force" -> "ute_force"). Confirmed via elementFromPoint sampling across the tag's
   text, which showed this div, not the tag, as the topmost paint at that spot. Scoped back
   to transparent so only the value-display divs the earlier fix targeted stay opaque. */
[data-baseweb="select"] div:has(> input) {{ background: transparent !important; }}
[data-baseweb="popover"], [data-baseweb="menu"], [role="listbox"] {{
    background: var(--dw-surface) !important;
}}
[role="option"] {{ background: var(--dw-surface) !important; color: var(--dw-text) !important; }}
[role="option"]:hover {{ background: var(--dw-surface-hover) !important; }}
[data-baseweb="tag"] {{ background: var(--dw-accent) !important; color: {'#0b0f19' if dark else '#ffffff'} !important; }}

.stSlider [data-baseweb="slider"] div[role="slider"] {{ background: var(--dw-accent) !important; }}
.stSlider [data-testid="stTickBar"] {{ background: transparent; }}

/* !important throughout: config.toml sets base="dark", so Streamlit ships dark button
   colours that otherwise win over these rules when the light theme is active.

   Selector is `.stButton button` (descendant), not `.stButton > button` (direct child) —
   any button with a `help=` tooltip (e.g. the theme toggle) gets wrapped by Streamlit in
   several extra tooltip-hover elements, pushing the real <button> three levels below
   .stButton. The direct-child combinator silently matched nothing for those buttons, so
   they fell back to Streamlit's own hardcoded-dark button style with no override in the
   fight at all — confirmed via getComputedStyle + matching stylesheet rules in devtools,
   which showed a single unimportant Streamlit rule painting the background and nothing of
   ours matching. Plain buttons with no `help=` happened to work either way, which is what
   made this look theme- or state-dependent at first (it wasn't — it was the tooltip
   wrapper). :focus/:focus-visible/:active are still covered explicitly so the resting,
   just-clicked state (no hover) reads correctly too. */
.stButton button,
.stButton button:focus,
.stButton button:focus-visible,
.stButton button:active {{
    border-radius: 9px !important;
    font-weight: 600 !important;
    background: var(--dw-surface-2) !important;
    color: var(--dw-text) !important;
    border: 1px solid var(--dw-border-strong) !important;
    outline: none !important;
    box-shadow: none !important;
    transition: all .15s ease;
}}
.stButton button *,
.stButton button:focus *,
.stButton button:focus-visible *,
.stButton button:active * {{ color: var(--dw-text) !important; }}
.stButton button:hover {{
    border-color: var(--dw-accent) !important;
    background: var(--dw-surface-hover) !important;
}}
.stButton button:hover, .stButton button:hover * {{ color: var(--dw-accent) !important; }}
/* Material icons (e.g. the theme toggle's sun/moon) render as an inline <svg fill="...">,
   not text — every rule above only ever sets `color`, which text/ligature icons would obey
   but an SVG's fill does not inherit automatically. Left uncovered, the icon kept
   Streamlit's own default fill, a pale grey tuned for the dark base theme, so it read as
   nearly invisible on a light background. `currentColor` tracks whatever `color` the rules
   above already resolved for the current state (rest/hover/primary) instead of needing a
   separate fill rule per state. */
.stButton button svg {{ fill: currentColor !important; }}
.stButton button[kind="primary"],
.stButton button[kind="primary"]:focus,
.stButton button[kind="primary"]:focus-visible,
.stButton button[kind="primary"]:active {{
    background: var(--dw-accent) !important;
    border-color: var(--dw-accent) !important;
}}
.stButton button[kind="primary"], .stButton button[kind="primary"] *,
.stButton button[kind="primary"]:focus, .stButton button[kind="primary"]:focus *,
.stButton button[kind="primary"]:active, .stButton button[kind="primary"]:active * {{
    color: {'#0b0f19' if dark else '#ffffff'} !important;
}}
.stButton button[kind="primary"]:hover {{ filter: brightness(1.08); }}

/* tables / expanders / alerts */
[data-testid="stDataFrame"], [data-testid="stTable"] {{
    background: var(--dw-surface); border-radius: var(--dw-radius);
}}
[data-testid="stExpander"] {{
    background: var(--dw-surface);
    border: 1px solid var(--dw-border) !important;
    border-radius: var(--dw-radius) !important;
}}
/* The summary (clickable header) row keeps Streamlit's own dark default background —
   config.toml sets base="dark", and that default isn't covered by the container rule
   above, which only paints the details box, not the summary within it. Text color was
   already overridden to the theme, so light mode ended up with dark text on a dark bar:
   effectively illegible. Harmless-looking in dark mode purely by coincidence (light text
   on a dark default happens to match), which is why it went unnoticed until now. */
[data-testid="stExpander"] summary {{
    color: var(--dw-text) !important;
    background: var(--dw-surface) !important;
}}
[data-testid="stExpander"] summary:hover {{ background: var(--dw-surface-hover) !important; }}
[data-testid="stExpander"] summary svg {{ fill: var(--dw-text-muted) !important; }}
[data-testid="stMetric"] {{
    background: var(--dw-surface);
    border: 1px solid var(--dw-border);
    border-radius: var(--dw-radius);
    padding: 14px 16px;
}}
[data-testid="stNotification"], .stAlert {{ border-radius: var(--dw-radius); }}

/* tooltips (the `help=` argument on widgets) — unstyled these render as a dark slab that
   looks broken against the light theme */
[data-testid="stTooltipContent"], [data-baseweb="tooltip"] {{
    background: var(--dw-surface) !important;
    color: var(--dw-text) !important;
    border: 1px solid var(--dw-border-strong) !important;
    border-radius: 8px !important;
    box-shadow: var(--dw-shadow-lg) !important;
    font-size: .84rem !important;
}}
[data-testid="stTooltipContent"] * , [data-baseweb="tooltip"] * {{
    color: var(--dw-text) !important; background: transparent !important;
}}
[data-testid="stTabs"] button {{ color: var(--dw-text-muted); }}
[data-testid="stTabs"] button[aria-selected="true"] {{
    color: var(--dw-accent); border-bottom-color: var(--dw-accent);
}}

/* ---- driftwatch components ---- */
.dw-header {{
    display: flex; align-items: center; gap: 15px;
    padding: 20px 24px; border-radius: 16px; margin-bottom: 22px;
    background: linear-gradient(135deg, var(--dw-accent-soft), transparent 70%);
    border: 1px solid var(--dw-accent-border);
}}
.dw-header .dw-icon {{ font-size: 30px; line-height: 1; color: var(--dw-accent); }}
.dw-header .dw-title {{ font-size: 1.6rem; font-weight: 700; color: var(--dw-text); margin: 0; }}
.dw-header .dw-subtitle {{ font-size: .93rem; color: var(--dw-text-muted); margin: 3px 0 0 0; }}

.dw-metric-row {{ display: flex; gap: 14px; flex-wrap: wrap; margin-bottom: 8px; }}
.dw-metric {{
    flex: 1; min-width: 155px;
    background: var(--dw-surface); border: 1px solid var(--dw-border);
    border-radius: var(--dw-radius); padding: 16px 18px;
    box-shadow: var(--dw-shadow); transition: all .15s ease;
}}
.dw-metric:hover {{ border-color: var(--dw-accent-border); transform: translateY(-1px); }}
.dw-metric-label {{
    font-size: .74rem; text-transform: uppercase; letter-spacing: .07em;
    color: var(--dw-text-muted); margin-bottom: 7px; font-weight: 600;
}}
.dw-metric-value {{
    font-family: 'JetBrains Mono', monospace; font-size: 1.7rem;
    font-weight: 600; color: var(--dw-text); line-height: 1.1;
}}
.dw-metric-sub {{ font-size: .77rem; color: var(--dw-text-faint); margin-top: 4px; }}

.dw-badge {{
    display: inline-block; padding: 3px 11px; border-radius: 999px;
    font-size: .74rem; font-weight: 700; color: {'#0b0f19' if dark else '#ffffff'};
}}

.dw-card {{
    background: var(--dw-surface); border: 1px solid var(--dw-border);
    border-radius: var(--dw-radius); padding: 15px 18px; margin-bottom: 10px;
    box-shadow: var(--dw-shadow); transition: all .15s ease;
}}
.dw-card:hover {{ border-color: var(--dw-accent-border); }}
.dw-card-title {{ font-weight: 650; color: var(--dw-text); font-size: 1rem; }}
/* Equal-height variant for card rows that sit above a row of buttons. Streamlit renders
   each column independently, so without a shared min-height the cards size to their own
   text and the buttons beneath them end up on different baselines. */
.dw-card-cta {{
    min-height: 132px;
    display: flex; flex-direction: column; gap: 6px;
}}
.dw-card-meta {{ color: var(--dw-text-muted); font-size: .82rem; }}
.dw-card-reason {{ color: var(--dw-text-muted); font-size: .86rem; margin-top: 7px; font-style: italic; }}

/* step / how-it-works blocks */
.dw-steps {{ display: flex; gap: 14px; flex-wrap: wrap; margin: 6px 0 18px 0; }}
.dw-step {{
    flex: 1; min-width: 190px; background: var(--dw-surface);
    border: 1px solid var(--dw-border); border-radius: var(--dw-radius); padding: 18px;
}}
.dw-step-num {{
    display: inline-flex; align-items: center; justify-content: center;
    width: 26px; height: 26px; border-radius: 50%;
    background: var(--dw-accent); color: {'#0b0f19' if dark else '#ffffff'};
    font-weight: 700; font-size: .82rem; margin-bottom: 10px;
}}
.dw-step-title {{ font-weight: 650; color: var(--dw-text); margin-bottom: 5px; }}
.dw-step-body {{ font-size: .86rem; color: var(--dw-text-muted); line-height: 1.5; }}

/* hero */
.dw-hero {{
    padding: 46px 40px; border-radius: 20px; margin-bottom: 26px;
    background: linear-gradient(135deg, var(--dw-accent-soft), transparent 65%);
    border: 1px solid var(--dw-accent-border);
}}
.dw-hero h1 {{ font-size: 2.6rem; font-weight: 750; margin: 0 0 12px 0; letter-spacing: -0.025em; }}
.dw-hero p {{ font-size: 1.06rem; color: var(--dw-text-muted); max-width: 720px; line-height: 1.6; margin: 0; }}
.dw-pill {{
    display: inline-block; padding: 5px 13px; border-radius: 999px;
    background: var(--dw-accent-soft); border: 1px solid var(--dw-accent-border);
    color: var(--dw-accent); font-size: .78rem; font-weight: 650;
    letter-spacing: .04em; text-transform: uppercase; margin-bottom: 16px;
}}

/* inline hint / callout */
.dw-hint {{
    background: var(--dw-accent-soft); border-left: 3px solid var(--dw-accent);
    border-radius: 8px; padding: 12px 16px; margin: 10px 0 16px 0;
    font-size: .88rem; color: var(--dw-text-muted);
}}
.dw-hint b {{ color: var(--dw-text); }}

/* empty state */
.dw-empty {{
    text-align: center; padding: 48px 28px; background: var(--dw-surface);
    border: 1px dashed var(--dw-border-strong); border-radius: 16px;
}}
.dw-empty-icon {{ font-size: 40px; margin-bottom: 12px; color: var(--dw-text-faint); }}
.dw-empty-title {{ font-size: 1.12rem; font-weight: 650; color: var(--dw-text); margin-bottom: 7px; }}
.dw-empty-body {{ font-size: .9rem; color: var(--dw-text-muted); max-width: 460px; margin: 0 auto; line-height: 1.55; }}

/* ---- top navigation ---- */
/* Streamlit's built-in page list only renders in the sidebar; hide it and use the custom
   top nav built from st.page_link in utils.top_nav(). */
[data-testid="stSidebarNav"] {{ display: none !important; }}

[data-testid="stPageLink"] a {{
    border-radius: 9px;
    padding: 7px 8px !important;
    color: var(--dw-text-muted) !important;
    font-weight: 550;
    font-size: .9rem;
    transition: all .13s ease;
    border: 1px solid transparent;
    justify-content: center;
    white-space: nowrap;
}}
/* stop long labels ("Investigation") being clipped mid-word */
[data-testid="stPageLink"] a p, [data-testid="stPageLink"] a span {{
    overflow: visible !important;
    text-overflow: clip !important;
    white-space: nowrap !important;
}}
/* Checked the live DOM directly (this Streamlit version renders :material/ icons as
   <span data-testid="stIconMaterial" color="#e8eef5">home</span> — a ligature-font span,
   not an SVG, so the fill:currentColor rule above was aimed at the wrong property and did
   nothing). Streamlit bakes a fixed color onto that span itself at render time, resolved
   from config.toml's theme (base="dark" -> a light colour meant for a dark background), and
   a same-specificity sibling declaration on the element itself always beats an inherited
   value from an ancestor — which is why colouring the parent <a> in the rule above never
   reached it. That static light colour on a light background is what made every nav icon
   nearly disappear. Targeting the icon span directly, with !important, is what's needed to
   win against Streamlit's own inline-equivalent colour. The button icons never had this
   problem because that rule already targets every descendant directly via `*` instead of
   relying on inheritance. */
[data-testid="stPageLink"] [data-testid="stIconMaterial"] {{ color: var(--dw-text-muted) !important; }}
[data-testid="stPageLink"] a:hover [data-testid="stIconMaterial"] {{ color: var(--dw-text) !important; }}
[data-testid="stPageLink"] a[aria-current="page"] [data-testid="stIconMaterial"],
[data-testid="stPageLink"] a.active [data-testid="stIconMaterial"] {{ color: var(--dw-accent) !important; }}
[data-testid="stPageLink"] svg {{ fill: currentColor !important; }}
/* Browsers are allowed to keep :visited overrides (privacy sandboxing) even against
   author !important rules in some cases, so a page you'd already opened once in this
   browser profile could otherwise keep showing the default purple "visited link" tint
   instead of the theme colour — noticed on Investigation after navigating there earlier
   in this same session. */
[data-testid="stPageLink"] a:visited {{ color: var(--dw-text-muted) !important; }}
[data-testid="stPageLink"] a:hover {{
    background: var(--dw-surface-hover) !important;
    color: var(--dw-text) !important;
    border-color: var(--dw-border);
}}
[data-testid="stPageLink"] a[aria-current="page"],
[data-testid="stPageLink"] a.active,
[data-testid="stPageLink"] a[aria-current="page"]:visited,
[data-testid="stPageLink"] a.active:visited {{
    background: var(--dw-accent-soft) !important;
    color: var(--dw-accent) !important;
    border-color: var(--dw-accent-border);
}}
.dw-nav-rule {{
    height: 1px; background: var(--dw-border);
    margin: 6px 0 22px 0;
}}

/* brand lockup */
.dw-brand {{ display: flex; align-items: center; gap: 10px; padding: 4px 0 14px 0; }}
.dw-brand-mark {{ font-size: 24px; color: var(--dw-accent); }}
.dw-brand-name {{ font-weight: 750; font-size: 1.12rem; color: var(--dw-text); letter-spacing: -0.01em; }}
.dw-brand-tag {{ font-size: .72rem; color: var(--dw-text-faint); text-transform: uppercase; letter-spacing: .08em; }}
</style>
"""


def apply_theme():
    """Inject the token set + component CSS for the active theme. Call once per page."""
    if "dw_theme" not in st.session_state:
        st.session_state["dw_theme"] = "dark"
    t = get_theme()
    css = _build_css(t, is_dark())
    st.markdown(css, unsafe_allow_html=True)


def _flip_theme():
    st.session_state["dw_theme"] = "light" if get_theme_name() == "dark" else "dark"


def theme_toggle(location="sidebar"):
    """Render the light/dark switch.

    Uses an on_click callback rather than a body-level `st.rerun()`. With st.rerun() the
    script executes twice per click — once to handle the button, once after the rerun —
    which doubled the cost of every theme switch on heavy pages. A callback mutates state
    before the (single) rerun instead.
    """
    container = st.sidebar if location == "sidebar" else st
    dark_now = get_theme_name() == "dark"
    label = "Light" if dark_now else "Dark"
    icon = ":material/light_mode:" if dark_now else ":material/dark_mode:"
    container.button(label, key="dw_theme_toggle", use_container_width=True, icon=icon,
                     on_click=_flip_theme, help="Switch between light and dark mode")


def plotly_theme(fig):
    """Apply active-theme colours to a Plotly figure.

    Plotly defaults to a white canvas, which is wrong in dark mode and subtly off in light
    mode, so every chart in the app is passed through here.
    """
    t = get_theme()
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter, sans-serif", color=t["text_muted"], size=12),
        margin=dict(l=10, r=10, t=34, b=10),
        hoverlabel=dict(bgcolor=t["surface"], bordercolor=t["border_strong"],
                        font_size=12, font_color=t["text"]),
        legend=dict(bgcolor="rgba(0,0,0,0)", font=dict(color=t["text_muted"])),
    )
    # Plotly's built-in "streamlit" template ships its own axis.tickfont colour, and a
    # per-axis tickfont always wins over the figure-level font set above — so without this,
    # axis tick/category labels silently ignore the theme and stay washed out (measured:
    # visibly low-contrast in both themes, worst on the light background where the default
    # skews pale-grey-on-white). tickfont/title.font must be set explicitly on the axes
    # themselves to actually override it.
    fig.update_xaxes(gridcolor=t["chart_grid"], zerolinecolor=t["chart_grid"],
                     linecolor=t["border"], tickfont=dict(color=t["text_muted"]),
                     title_font=dict(color=t["text_muted"]))
    fig.update_yaxes(gridcolor=t["chart_grid"], zerolinecolor=t["chart_grid"],
                     linecolor=t["border"], tickfont=dict(color=t["text"]),
                     title_font=dict(color=t["text_muted"]))
    return fig


def accent_scale():
    """Sequential colour scale for charts, in the active theme's accent."""
    return ["#2e2a5c", "#818cf8"] if is_dark() else ["#e0ddfa", "#4f46e5"]
