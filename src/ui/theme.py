"""Shared visual theme for Green Hydrogen Planner (Streamlit)."""
from __future__ import annotations

import html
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
            title=dict(x=0, xanchor="left"),
            xaxis=axis, yaxis=axis,
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0,
                        bgcolor="rgba(0,0,0,0)", font=dict(size=11)),
            margin=dict(l=90, r=24, t=64, b=64),
            hovermode="x unified",
            hoverlabel=dict(bgcolor=CARD, bordercolor=BORDER, font=dict(color=TEXT)),
        )
    )
    pio.templates.default = f"plotly_white+{PLOTLY_TEMPLATE_NAME}"


_CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=JetBrains+Mono:wght@500&display=swap');
html, body, [class*="css"], .stApp {{ font-family: 'DM Sans', 'Segoe UI', sans-serif; color: {TEXT}; }}
.stApp {{ background: {BACKGROUND}; }}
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
section[data-testid="stSidebar"] a[data-testid="stSidebarNavLink"] {{ border-radius:8px; }}
section[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"] {{ border-radius:8px; }}
section[data-testid="stSidebar"] .st-key-ghp-nav-active [data-testid="stPageLink-NavLink"] {{
  background:#F0FDFA; color:{PRIMARY};
}}
section[data-testid="stSidebar"] .st-key-ghp-nav-active [data-testid="stPageLink-NavLink"] * {{
  color:{PRIMARY};
}}
.ghp-kpi .lbl {{ font-size:.75rem; text-transform:uppercase; letter-spacing:.07em; color:{MUTED}; font-weight:600; }}
.ghp-kpi .val {{ font-family:'JetBrains Mono', monospace; font-size:1.45rem; font-weight:500; color:{TEXT};
  margin-top:.35rem; white-space:nowrap; word-break:normal; overflow-x:auto; }}
.ghp-kpi .val.ghp-date {{ font-family:'DM Sans',sans-serif; font-size:clamp(.78rem,1.1vw,1rem); }}
.ghp-kpi .unit {{ font-size:.8rem; color:{MUTED}; margin-left:.25rem; font-family:'DM Sans',sans-serif; }}
.ghp-kpi .delta {{ font-size:.8rem; margin-top:.25rem; color:{MUTED}; }}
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
    safe_color = color if isinstance(color, str) and color.startswith("#") and len(color) in (4, 7) \
        and all(c in "0123456789abcdefABCDEF" for c in color[1:]) else PRIMARY
    unit_html = f'<span class="unit">{_esc(unit)}</span>' if unit else ""
    date_class = " ghp-date" if display_value(value).endswith((" LST", " UTC")) else ""
    delta_html = f'<div class="delta">{_esc(delta)}</div>' if delta else ""
    st.markdown(
        f'<div class="ghp-kpi" style="--kpi:{safe_color}"><div class="lbl">{_esc(label)}</div>'
        f'<div class="val{date_class}">{_esc(value)}{unit_html}</div>{delta_html}</div>',
        unsafe_allow_html=True,
    )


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
