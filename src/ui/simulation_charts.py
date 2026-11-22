"""Plotly figures for saved simulation runs. Read-only; values come from stored steps."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from src.ui.theme import PRIMARY, chart_layout

# Approved palette (theme colorway): amber, sky, emerald, red, indigo, slate.
AVAILABLE = "#0EA5E9"
ELECTROLYZER = PRIMARY
HYDROGEN = "#10B981"
CURTAILED = "#EF4444"
STORAGE = "#6366F1"
DEMAND = "#334155"
MET = DEMAND
UNMET = "#F59E0B"
REFERENCE = "#94A3B8"
# Categorical run identity is intentionally separate from the domain's energy
# encoding (solar, wind, hydrogen, curtailment, storage, demand).
RUN_COLORS = ("#7C3AED", "#DB2777", "#64748B", "#92400E")
_LST = "%d %b %Y, %H:%M LST"


def _times(steps: pd.DataFrame) -> pd.Series:
    return pd.to_datetime(steps["step_time"], errors="coerce")


def power_flow_figure(steps: pd.DataFrame) -> go.Figure:
    """Available renewable power split into electrolyzer use and curtailment (MW)."""
    t = _times(steps)
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=t, y=steps["electrolyzer_mw"], name="Electrolyzer (MW)", stackgroup="flow",
                             mode="lines", line=dict(color=ELECTROLYZER, width=1),
                             hovertemplate="Electrolyzer %{y:,.2f} MW<extra></extra>"))
    fig.add_trace(go.Scatter(x=t, y=steps["curtailed_mwh"], name="Curtailed (MW)", stackgroup="flow",
                             mode="lines", line=dict(color=CURTAILED, width=1),
                             hovertemplate="Curtailed %{y:,.2f} MW<extra></extra>"))
    fig.add_trace(go.Scatter(x=t, y=steps["available_mw"], name="Available renewable (MW)", mode="lines",
                             line=dict(color=AVAILABLE, width=1.6, dash="dot"),
                             hovertemplate="Available %{y:,.2f} MW<extra></extra>"))
    fig.update_xaxes(hoverformat=_LST)
    return chart_layout(fig, "Power flow: available, electrolyzer, curtailed", "Local solar time (LST)",
                        "Power (MW)", height=440)


def storage_figure(steps: pd.DataFrame, capacity_kg: float, minimum_kg: float) -> go.Figure:
    """Post-demand storage level with capacity and minimum reserve reference lines."""
    t = _times(steps)
    fig = go.Figure(go.Scatter(x=t, y=steps["storage_level_kg"], name="Stored hydrogen (kg)", mode="lines",
                               line=dict(color=STORAGE, width=2), fill="tozeroy",
                               fillcolor="rgba(99,102,241,.10)",
                               hovertemplate="Stored %{y:,.1f} kg<extra></extra>"))
    for value, name, dash in ((capacity_kg, "Capacity", "dash"), (minimum_kg, "Minimum reserve", "dot")):
        fig.add_trace(go.Scatter(x=[t.min(), t.max()], y=[value, value], name=f"{name} ({value:,.0f} kg)",
                                 mode="lines", line=dict(color=REFERENCE, width=1.2, dash=dash),
                                 hoverinfo="skip"))
    fig.update_xaxes(hoverformat=_LST)
    fig.update_yaxes(rangemode="tozero")
    return chart_layout(fig, "Hydrogen storage level", "Local solar time (LST)", "Stored hydrogen (kg)",
                        height=420)


def daily_frame(steps: pd.DataFrame) -> pd.DataFrame:
    """Aggregate hourly steps by LST calendar day (sums only; partial days stay partial)."""
    frame = steps.assign(day=_times(steps).dt.floor("D"))
    return frame.groupby("day", as_index=False)[["h2_produced_kg", "demand_met_kg", "unmet_kg"]].sum()


def demand_figure(steps: pd.DataFrame) -> go.Figure:
    """Hourly demand (daily demand / 24) split into supplied and unmet kg."""
    t = _times(steps)
    fig = go.Figure()
    fig.add_trace(go.Bar(x=t, y=steps["demand_met_kg"], name="Demand met (kg)", marker_color=MET,
                         hovertemplate="Met %{y:,.2f} kg<extra></extra>"))
    fig.add_trace(go.Bar(x=t, y=steps["unmet_kg"], name="Unmet demand (kg)", marker_color=UNMET,
                         hovertemplate="Unmet %{y:,.2f} kg<extra></extra>"))
    fig.update_layout(barmode="stack", bargap=0.05)
    fig.update_xaxes(hoverformat=_LST)
    return chart_layout(fig, "Hourly hydrogen demand: met and unmet", "Local solar time (LST)",
                        "Hydrogen (kg/h)", height=420)


def daily_h2_demand_figure(steps: pd.DataFrame) -> go.Figure:
    daily = daily_frame(steps)
    fig = go.Figure()
    fig.add_trace(go.Bar(x=daily["day"], y=daily["h2_produced_kg"], name="Produced (kg)",
                         marker_color=HYDROGEN,
                         hovertemplate="%{x|%d %b %Y} LST<br>Produced %{y:,.1f} kg<extra></extra>"))
    fig.add_trace(go.Bar(x=daily["day"], y=daily["demand_met_kg"], name="Demand met (kg)", marker_color=MET,
                         hovertemplate="Met %{y:,.1f} kg<extra></extra>"))
    fig.add_trace(go.Bar(x=daily["day"], y=daily["unmet_kg"], name="Unmet (kg)", marker_color=UNMET,
                         hovertemplate="Unmet %{y:,.1f} kg<extra></extra>"))
    fig.update_layout(barmode="group")
    fig.update_xaxes(tickformat="%d %b")
    return chart_layout(fig, "Daily hydrogen produced vs demand", "Day (LST)", "Hydrogen (kg/day)",
                        height=400)


_GROUPS = (
    ("Hydrogen (kg)", (("total_h2_kg", "Total H2"), ("unmet_demand_kg", "Unmet"))),
    ("Energy (MWh)", (("curtailed_mwh", "Curtailed"),)),
    ("Share (%)", (("utilization_pct", "Utilization"), ("curtailment_pct", "Curtailment"),
                   ("storage_full_pct", "Storage full"))),
)


def compare_bars_figures(reports: list[dict], labels: list[str]) -> list[go.Figure]:
    """One full-width grouped bar figure per unit, so kg, MWh and % never share an axis."""
    figures = []
    for unit, metrics in _GROUPS:
        fig = go.Figure()
        for i, (report, label) in enumerate(zip(reports, labels)):
            fig.add_trace(go.Bar(x=[m[1] for m in metrics], y=[report["kpis"][m[0]] for m in metrics],
                                 name=label, marker_color=RUN_COLORS[i % len(RUN_COLORS)],
                                 hovertemplate=f"{label}<br>%{{x}} %{{y:,.2f}} {unit}<extra></extra>"))
        fig.update_layout(barmode="group", hovermode="closest")
        figures.append(chart_layout(fig, f"Saved run KPIs: {unit}", "KPI", unit, height=380))
    return figures


def compare_storage_figure(reports: list[dict], labels: list[str]) -> go.Figure:
    """Saved storage levels on their actual LST timestamps; no resampling or alignment."""
    fig = go.Figure()
    for i, (report, label) in enumerate(zip(reports, labels)):
        steps = report["steps"]
        fig.add_trace(go.Scatter(x=_times(steps), y=steps["storage_level_kg"], name=label, mode="lines",
                                 line=dict(color=RUN_COLORS[i % len(RUN_COLORS)], width=2),
                                 hovertemplate=f"{label}<br>%{{y:,.1f}} kg<extra></extra>"))
    fig.update_xaxes(hoverformat=_LST)
    fig.update_yaxes(rangemode="tozero")
    return chart_layout(fig, "Saved storage levels (actual LST times)", "Local solar time (LST)",
                        "Stored hydrogen (kg)", height=440)
