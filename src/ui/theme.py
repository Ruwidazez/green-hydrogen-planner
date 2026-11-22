"""Shared visual theme for Green Hydrogen Planner (Streamlit)."""
from __future__ import annotations

import html
import textwrap
from typing import Optional

import streamlit as st
from src.ui.formatting import display_value

PRIMARY = "#0F766E"
PRIMARY_DARK = "#115E59"
PRIMARY_SOFT = "#CCFBF1"
BACKGROUND = "#F8FAFC"
CARD = "#FFFFFF"
TEXT = "#0F172A"
MUTED = "#475569"
BORDER = "#E2E8F0"

TAGLINE = "Forecast renewables. Simulate green hydrogen. Plan with confidence."

PLOTLY_TEMPLATE_NAME = "ghp"
PLOTLY_TEMPLATE = f"plotly_white+{PLOTLY_TEMPLATE_NAME}"
# Pixels reserved above the plot area: title band (about 44 px) plus a separate
# legend band beneath it. Charts without a legend only need the title band.
CHART_TOP_LEGEND = 158
CHART_TOP_PLAIN = 112
ALGORITHM_COLORS = {"Random Forest": PRIMARY, "Linear Regression": "#94A3B8"}


def algorithm_color(name: object, fallback: str = "#6366F1") -> str:
    """Colour keyed by algorithm name, never by sorted/enumerated position."""
    return ALGORITHM_COLORS.get(str(name), fallback)


def chart_layout(fig, title: str, x_title: str, y_title: str, height: int = 360,
                 legend: bool = True, right: int = 24, left: int = 84):
    """Shared title/legend/axis spacing. Title sits in its own band at the top of the
    figure; the legend occupies a reserved band between the title and the plot area."""
    import plotly.io as pio
    if PLOTLY_TEMPLATE_NAME not in pio.templates:
        _register_plotly_template()
    fig.update_layout(
        template=PLOTLY_TEMPLATE, height=max(height, 420), showlegend=legend,
        title=dict(text="<br>".join(html.escape(line) for line in textwrap.wrap(title, 32)),
                   x=0, xanchor="left", xref="container", yref="container", y=1,
                   yanchor="top", pad=dict(t=14, l=12), font=dict(size=15)),
        legend=dict(orientation="h", yanchor="bottom", y=1.03, xanchor="left", x=0,
                    yref="paper", bgcolor="rgba(0,0,0,0)", font=dict(size=11)),
        margin=dict(l=left, r=right, t=CHART_TOP_LEGEND if legend else CHART_TOP_PLAIN, b=64),
    )
    fig.update_xaxes(title_text=x_title, automargin=True, title_standoff=12)
    fig.update_yaxes(title_text=y_title, automargin=True, title_standoff=14)
    return fig


def _esc(value: object) -> str:
    """Escape any dynamic value for safe HTML embedding."""
    return html.escape(display_value(value), quote=True)


def _register_plotly_template() -> None:
    """Register a shared Plotly template: light grid, top legend, unit-friendly axes."""
    import plotly.graph_objects as go
    import plotly.io as pio
    axis = dict(
        showgrid=True, gridcolor="#E5E7EB", gridwidth=1, zeroline=False, automargin=True,
        linecolor=BORDER, ticks="outside", tickcolor=BORDER,
        title=dict(font=dict(size=12, color=MUTED)), tickfont=dict(size=11, color=MUTED),
    )
    pio.templates[PLOTLY_TEMPLATE_NAME] = go.layout.Template(
        layout=go.Layout(
            font=dict(family="DM Sans, system-ui, sans-serif", size=12, color=TEXT),
            paper_bgcolor=CARD, plot_bgcolor=CARD,
            colorway=["#F59E0B", "#0EA5E9", "#10B981", "#EF4444", "#6366F1", "#334155"],
            title=dict(x=0, xanchor="left", xref="container", yref="container", y=1,
                       yanchor="top", pad=dict(t=14, l=12), font=dict(size=15)),
            xaxis=axis, yaxis=axis,
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0,
                        bgcolor="rgba(0,0,0,0)", font=dict(size=11)),
            margin=dict(l=90, r=24, t=CHART_TOP_LEGEND, b=64),
            hovermode="x unified",
            hoverlabel=dict(bgcolor=CARD, bordercolor=BORDER, font=dict(color=TEXT)),
        )
    )
    pio.templates.default = f"plotly_white+{PLOTLY_TEMPLATE_NAME}"


_CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=JetBrains+Mono:wght@500&display=swap');
html, body, [class*="css"], .stApp {{ font-family: 'DM Sans', 'Segoe UI', sans-serif; color: {TEXT};
  font-feature-settings: "locl" 0; font-variant-numeric: lining-nums tabular-nums; }}
.stApp {{ background: {BACKGROUND}; }}
[data-testid="stNumberInput"] input, [data-testid="stTextInput"] input,
[data-testid="stTextArea"] textarea, .ghp-kpi .val, .ghp-card, .js-plotly-plot {{
  font-feature-settings: "locl" 0; font-variant-numeric: lining-nums tabular-nums;
}}
[data-testid="stNumberInput"] input, .ghp-kpi .val, .ghp-unit-values {{
  font-family: Arial, "Segoe UI", sans-serif; direction:ltr; unicode-bidi:isolate;
}}
#MainMenu, footer {{ display: none; }}
[data-testid="stSidebarNav"] {{ display:none !important; }}
.block-container {{ padding-top: 2rem; max-width: 1200px; }}
section[data-testid="stSidebar"] {{ background: {CARD}; border-right: 1px solid {BORDER}; }}
section[data-testid="stSidebar"] [data-testid="stVerticalBlock"] {{ gap: .45rem; }}
section[data-testid="stSidebar"] hr {{ margin: .6rem 0; }}
.stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primary"],
button[data-testid="stBaseButton-primary"], button[data-testid="baseButton-primary"] {{
  background: {PRIMARY}; border: 1px solid {PRIMARY}; color: #F8FAFC; font-weight: 600; border-radius: 8px;
}}
button[data-testid="stBaseButton-primary"]:hover, button[data-testid="baseButton-primary"]:hover {{
  background: {PRIMARY_DARK}; border-color: {PRIMARY_DARK};
}}
div[data-testid="stForm"] {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: 14px;
  padding: 1.75rem 1.75rem 1.25rem; box-shadow: 0 1px 2px rgba(15,23,42,.04), 0 12px 32px -12px rgba(15,118,110,.18); }}
.ghp-logo {{ display:flex; align-items:center; gap:.6rem; margin-bottom:.7rem; }}
.ghp-logo svg {{ flex-shrink:0; }}
.ghp-logo .name {{ font-weight:700; font-size:1.05rem; letter-spacing:-.01em; color:{TEXT}; line-height:1.1; }}
.ghp-logo .loc {{ display:block; margin-top:.4rem; line-height:1.5; font-size:.72rem; color:{MUTED}; letter-spacing:.08em; text-transform:uppercase; }}
.ghp-header {{ display:flex; align-items:flex-start; gap:.9rem; padding-bottom:1rem; margin-bottom:1.25rem;
  border-bottom:1px solid {BORDER}; }}
.ghp-header .icon {{ width:40px; height:40px; border-radius:10px; background:{PRIMARY_SOFT}; color:{PRIMARY};
  display:flex; align-items:center; justify-content:center; font-weight:700; font-size:.85rem; flex-shrink:0; }}
.ghp-header h1 {{ font-size:1.6rem; font-weight:700; margin:0; padding:0; letter-spacing:-.02em; color:{TEXT}; }}
.ghp-header p {{ margin:.2rem 0 0; color:{MUTED}; font-size:.95rem; }}
.ghp-kpi {{ background:{CARD}; border:1px solid {BORDER}; border-radius:12px; padding:1rem 1.1rem;
  border-top:3px solid var(--kpi); height:100%; box-shadow:0 1px 3px rgba(15,23,42,.04); }}
.ghp-kpi-grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(min(100%,17rem),1fr));
  gap:1rem; margin-bottom:1.5rem; }}
.ghp-kpi-grid .ghp-kpi {{ box-sizing:border-box; }}
section[data-testid="stSidebar"] a[data-testid="stSidebarNavLink"] {{ border-radius:8px; }}
section[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"] {{ border-radius:8px; }}
section[data-testid="stSidebar"] .st-key-ghp-nav-active [data-testid="stPageLink-NavLink"] {{
  background:#F0FDFA; color:{PRIMARY};
}}
section[data-testid="stSidebar"] .st-key-ghp-nav-active [data-testid="stPageLink-NavLink"] * {{
  color:{PRIMARY};
}}
.ghp-kpi .lbl {{ font-size:.72rem; text-transform:uppercase; letter-spacing:.05em; color:{MUTED}; font-weight:600;
  line-height:1.35; white-space:normal; word-break:normal; overflow-wrap:normal; hyphens:none; }}
.ghp-kpi .val {{ font-family:'JetBrains Mono', monospace; font-size:clamp(1.05rem, .9rem + .6vw, 1.45rem);
  font-weight:500; color:{TEXT}; margin-top:.35rem; line-height:1.25; white-space:normal;
  word-break:normal; overflow-wrap:normal; overflow:visible; }}
.ghp-kpi .unit {{ font-size:.8rem; color:{MUTED}; margin-left:.25rem; font-family:'DM Sans',sans-serif;
  white-space:nowrap; display:inline-block; }}
.ghp-kpi .val.ghp-date {{ font-family:'DM Sans',sans-serif; font-size:clamp(.9rem, .8rem + .35vw, 1.05rem);
  white-space:nowrap; letter-spacing:-.01em; }}
.ghp-kpi .delta {{ font-size:.8rem; margin-top:.25rem; color:{MUTED}; word-break:normal; overflow-wrap:normal; }}
/* Reflow: any Streamlit column narrower than ~15rem wraps to a new row rather than squeezing content. */
[data-testid="stHorizontalBlock"] {{ flex-wrap:wrap; row-gap:1rem; }}
[data-testid="stHorizontalBlock"] > [data-testid="stColumn"],
[data-testid="stHorizontalBlock"] > [data-testid="column"] {{ min-width:min(100%, 15rem); flex:1 1 15rem; }}
/* Four-card groups use balanced pairs rather than orphaning their final card. */
[data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"]:nth-child(4)):not(:has(> [data-testid="stColumn"]:nth-child(5))) > [data-testid="stColumn"] {{
  flex-basis:calc(50% - 1rem);
}}
/* The native toolbar is not needed for these read-only analytics. */
.js-plotly-plot .modebar {{ display:none !important; }}
.stButton > button, .stDownloadButton > button, .stFormSubmitButton > button {{
  min-height:44px; height:auto; padding:.5rem 1rem; white-space:normal; }}
.stButton > button p, .stDownloadButton > button p, .stFormSubmitButton > button p {{
  white-space:normal; word-break:normal; overflow-wrap:normal; text-overflow:clip; overflow:visible; }}
.ghp-badge {{ display:inline-block; padding:.15rem .55rem; border-radius:999px; font-size:.72rem; font-weight:600;
  letter-spacing:.04em; text-transform:uppercase; border:1px solid; }}
.ghp-empty {{ background:{CARD}; border:1px dashed #CBD5E1; border-radius:12px; padding:2rem 1.5rem;
  text-align:center; color:{MUTED}; }}
.ghp-empty .ring {{ width:44px; height:44px; margin:0 auto .75rem; border-radius:50%; border:2px solid {PRIMARY_SOFT};
  display:flex; align-items:center; justify-content:center; color:{PRIMARY}; }}
.ghp-card {{ background:{CARD}; border:1px solid {BORDER}; border-radius:12px; padding:1.25rem 1.4rem; }}
.ghp-card h3 {{ font-size:1rem; margin:0 0 .5rem; color:{TEXT}; }}
.ghp-card ul {{ margin:.25rem 0 0 1.1rem; padding:0; color:{MUTED}; }}
.ghp-card li {{ margin:.2rem 0; }}
.ghp-tag {{ display:inline-block; background:{PRIMARY_SOFT}; color:{PRIMARY_DARK}; font-size:.72rem; font-weight:600;
  padding:.15rem .5rem; border-radius:6px; letter-spacing:.04em; text-transform:uppercase; }}
.ghp-login-head {{ text-align:center; margin: 2.5rem 0 1.25rem; }}
.ghp-login-head .ghp-logo {{ justify-content:center; }}
.ghp-login-head .tag {{ color:{MUTED}; margin-top:.75rem; font-size:.95rem; }}
.ghp-foot {{ text-align:center; color:#94A3B8; font-size:.75rem; margin-top:1rem; }}
@media (max-width: 768px) {{
  .block-container {{ padding: 4rem .9rem 1rem; }}
  .ghp-header h1 {{ font-size:1.3rem; }}
  div[data-testid="stForm"] {{ padding:1.25rem 1rem 1rem; }}
  .ghp-login-head {{ margin-top:1rem; }}
  [data-testid="stHorizontalBlock"] > [data-testid="stColumn"],
  [data-testid="stHorizontalBlock"] > [data-testid="column"] {{ min-width:100%; }}
}}
</style>
"""


def apply_theme() -> None:
    """Inject global CSS and register the shared Plotly template."""
    st.markdown(_CSS, unsafe_allow_html=True)
    _register_plotly_template()


def _logo_svg(size: int = 36) -> str:
    """Return the inline SVG leaf + H2 mark."""
    return (
        f'<svg width="{size}" height="{size}" viewBox="0 0 40 40" xmlns="http://www.w3.org/2000/svg" '
        'role="img" aria-label="Green Hydrogen Planner logo">'
        f'<rect width="40" height="40" rx="10" fill="{PRIMARY}"/>'
        '<path d="M9 30C9 18 17 10 31 9C31 22 23 30 11 30Z" fill="#F8FAFC" opacity=".18"/>'
        '<path d="M11 29C15 23 20 18 27 13" stroke="#99F6E4" stroke-width="1.6" fill="none" stroke-linecap="round"/>'
        '<text x="20" y="25" text-anchor="middle" font-family="DM Sans, sans-serif" font-size="13" '
        'font-weight="700" fill="#F8FAFC">H<tspan font-size="8" dy="3">2</tspan></text>'
        "</svg>"
    )


def logo(size: int = 36, show_text: bool = True) -> str:
    """Return logo HTML (SVG mark plus wordmark). Render with st.markdown(..., unsafe_allow_html=True)."""
    text = (
        '<div><div class="name">Green Hydrogen Planner</div>'
        '<div class="loc">Duqm, Oman</div></div>'
        if show_text else ""
    )
    return f'<div class="ghp-logo">{_logo_svg(int(size))}{text}</div>'


def page_header(title: str, subtitle: str = "", icon: Optional[str] = None) -> None:
    """Render a page title block with optional short text icon (e.g. 'H2', 'PV')."""
    icon_html = f'<div class="icon">{_esc(icon)[:3]}</div>' if icon else ""
    sub_html = f"<p>{_esc(subtitle)}</p>" if subtitle else ""
    st.markdown(
        f'<div class="ghp-header">{icon_html}<div><h1>{_esc(title)}</h1>{sub_html}</div></div>',
        unsafe_allow_html=True,
    )


def kpi_card(label: str, value: object, unit: str = "", delta: Optional[str] = None,
             color: str = PRIMARY) -> None:
    """Render a KPI card. All dynamic text is escaped."""
    st.markdown(kpi_html(label, value, unit, delta, color), unsafe_allow_html=True)


def kpi_html(label: str, value: object, unit: str = "", delta: Optional[str] = None,
             color: str = PRIMARY) -> str:
    """KPI card HTML: the number never breaks; number and unit wrap only as a whole."""
    safe_color = color if isinstance(color, str) and color.startswith("#") and len(color) in (4, 7) \
        and all(c in "0123456789abcdefABCDEF" for c in color[1:]) else PRIMARY
    # U+2060 WORD JOINER forbids a line break between the number and its unit.
    unit_html = f'\u2060<span class="unit">{_esc(unit)}</span>' if unit else ""
    date_class = " ghp-date" if display_value(value).endswith((" LST", " UTC")) else ""
    delta_html = f'<div class="delta">{_esc(delta)}</div>' if delta else ""
    return (f'<div class="ghp-kpi" style="--kpi:{safe_color}"><div class="lbl">{_esc(label)}</div>'
            f'<div class="val{date_class}">{_esc(value)}{unit_html}</div>'
            f'{delta_html}</div>')


_PRIORITY = {
    "high": ("#B91C1C", "#FEF2F2", "#FECACA"),
    "critical": ("#B91C1C", "#FEF2F2", "#FECACA"),
    "medium": ("#B45309", "#FFFBEB", "#FDE68A"),
    "low": (PRIMARY, "#F0FDFA", "#99F6E4"),
}


def priority_badge(level: str) -> str:
    """Return HTML for a priority badge (high/medium/low)."""
    key = str(level or "").strip().lower()
    fg, bg, bd = _PRIORITY.get(key, (MUTED, "#F1F5F9", BORDER))
    return (f'<span class="ghp-badge" style="color:{fg};background:{bg};border-color:{bd}">'
            f"{_esc(level or 'n/a')}</span>")


def empty_state(message: str) -> None:
    """Render a composed empty-state panel."""
    st.markdown(
        '<div class="ghp-empty"><div class="ring">'
        f'<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="{PRIMARY}" stroke-width="2">'
        '<path d="M4 20h16M6 16V9M12 16V5M18 16v-4"/></svg></div>'
        f"<div>{_esc(message)}</div></div>",
        unsafe_allow_html=True,
    )
