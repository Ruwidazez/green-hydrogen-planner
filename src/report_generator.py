"""Read-only CSV and PDF exports for saved hydrogen simulation runs."""
from __future__ import annotations

import csv
from html import escape
from io import BytesIO, StringIO
import re
from typing import Any

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

from src.auth import User
from src.db import DatabaseManager
from src.simulation_engine import SimulationEngine
from src.ui.formatting import display_value, friendly_datetime
from src.ui.theme import BORDER, MUTED, PRIMARY, TEXT

SYSTEM_NAME = "Green Hydrogen Planner"
_INPUTS = (
    ("pv_capacity_mw", "PV capacity", "MW"),
    ("wind_capacity_mw", "Wind capacity", "MW"),
    ("electrolyzer_mw", "Electrolyzer capacity", "MW"),
    ("min_load_pct", "Minimum load", "%"),
    ("kwh_per_kg", "Specific energy consumption", "kWh/kg"),
    ("storage_capacity_kg", "Storage capacity", "kg"),
    ("min_storage_kg", "Minimum storage", "kg"),
    ("initial_storage_kg", "Initial storage", "kg"),
    ("daily_demand_kg", "Daily demand", "kg/day"),
)
_KPIS = (
    ("total_h2_kg", "Total hydrogen", 1, "kg"),
    ("utilization_pct", "Electrolyzer utilization", 1, "%"),
    ("unmet_demand_kg", "Unmet demand", 1, "kg"),
    ("curtailed_mwh", "Curtailed energy", 1, "MWh"),
    ("curtailment_pct", "Curtailment share", 1, "% of available"),
    ("storage_full_pct", "Storage full", 1, "% of hours"),
)
_STEPS = (
    ("step_time", "Time (LST)"),
    ("available_mw", "Available (MW)"),
    ("electrolyzer_mw", "Electrolyzer (MW)"),
    ("h2_produced_kg", "H2 produced (kg)"),
    ("storage_level_kg", "Storage (kg)"),
    ("demand_met_kg", "Demand met (kg)"),
    ("unmet_kg", "Unmet (kg)"),
    ("curtailed_mwh", "Curtailed (MWh)"),
)
_PAGE_WIDTH, _PAGE_HEIGHT = A4
_TEAL = colors.HexColor(PRIMARY)
_TEXT = colors.HexColor(TEXT)
_MUTED = colors.HexColor(MUTED)
_BORDER = colors.HexColor(BORDER)
_LIGHT = colors.HexColor("#F8FAFC")
_PALETTE = {
    "high": colors.HexColor("#B91C1C"),
    "medium": colors.HexColor("#B45309"),
    "low": colors.HexColor(PRIMARY),
}
_CHART_COLORS = {
    "available": "#0EA5E9",
    "electrolyzer": PRIMARY,
    "curtailed": "#EF4444",
    "storage": "#6366F1",
    "reference": "#94A3B8",
}
_CHART_DPI = 220
_CHART_WIDTH_PX = 2420
_CHART_HEIGHT_PX = 1430
_REPORT_SUBTITLE = "Saved run results"


def _forecast_end(report: dict[str, Any]) -> pd.Timestamp:
    run = report["run"]
    return pd.Timestamp(run["start_time"]) + pd.Timedelta(hours=int(run["horizon_days"]) * 24 - 1)


def _period_label(report: dict[str, Any]) -> str:
    run = report["run"]
    return (f"{friendly_datetime(run['start_time'])} to "
            f"{friendly_datetime(_forecast_end(report))}")


def _input_rows(run: dict[str, Any]) -> list[tuple[str, str, str]]:
    """Use the same two-decimal input display as the Simulation page."""
    capacity = run.get("storage_capacity_kg") or 0
    rows = [("Scenario name", str(run.get("scenario_name", "—")), "")]
    for key, label, unit in _INPUTS:
        value = display_value(run.get(key), 2)
        if key in ("min_storage_kg", "initial_storage_kg") and capacity:
            value += f" ({display_value(run[key] / capacity * 100, 2)}% of capacity)"
        rows.append((label, value, unit))
    return rows


def _kpi_rows(report: dict[str, Any]) -> list[tuple[str, str, str]]:
    return [(label, display_value(report["kpis"][key], places), unit)
            for key, label, places, unit in _KPIS]


def _run_details(report: dict[str, Any]) -> list[tuple[str, str]]:
    run = report["run"]
    return [
        ("System", SYSTEM_NAME),
        ("Run ID", display_value(run["run_id"], 0)),
        ("Scenario", str(run["scenario_name"])),
        ("Location", str(run["location_name"])),
        ("Forecast run", display_value(run["forecast_run_id"], 0)),
        ("Forecast period (LST)", _period_label(report)),
        ("User", str(run["username"])),
        ("Run date (UTC)", friendly_datetime(run["run_at"], "UTC")),
    ]


def _csv_table(output: csv.writer, title: str, rows: list[tuple[str, str, str]]) -> None:
    output.writerow([])
    output.writerow([title])
    output.writerow(["Field", "Saved value", "Unit"])
    output.writerows(rows)


def _csv_bytes(report: dict[str, Any]) -> bytes:
    """Create a human-readable CSV with displayed rounding and saved hourly rows."""
    output = StringIO(newline="")
    writer = csv.writer(output, lineterminator="\r\n")
    writer.writerow(["Green Hydrogen Planner", "Simulation report"])
    writer.writerows(_run_details(report)[1:])
    _csv_table(writer, "Scenario inputs", _input_rows(report["run"]))
    _csv_table(writer, "Key performance indicators", _kpi_rows(report))

    writer.writerow([])
    writer.writerow(["Recommendations"])
    writer.writerow(["Priority", "Category", "Recommendation"])
    recommendations = report["recommendations"]
    if recommendations:
        writer.writerows((str(item["priority"]).title(), str(item["category"]),
                          str(item["message"])) for item in recommendations)
    else:
        writer.writerow(["—", "Within thresholds",
                         "The scenario operates within all configured thresholds."])

    writer.writerow([])
    writer.writerow(["Hourly simulation steps"])
    writer.writerow([label for _, label in _STEPS])
    steps = report["steps"]
    for row in steps.itertuples(index=False):
        values = row._asdict()
        writer.writerow([
            friendly_datetime(values["step_time"]),
            *(display_value(values[key], 3) for key, _ in _STEPS[1:]),
        ])
    return output.getvalue().encode("utf-8")


def _paragraph(text: object, style: ParagraphStyle) -> Paragraph:
    return Paragraph(escape(str(text)).replace("\n", "<br/>"), style)


def _styled_table(rows: list[list[Any]], widths: list[float], *, header: bool = True,
                  compact: bool = False) -> Table:
    table = Table(rows, colWidths=widths, repeatRows=1 if header else 0, hAlign="LEFT")
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), _LIGHT if header else colors.white),
        ("TEXTCOLOR", (0, 0), (-1, 0), _TEXT),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5 if compact else 9),
        ("LEADING", (0, 0), (-1, -1), 11 if compact else 12),
        ("TEXTCOLOR", (0, 1), (-1, -1), _TEXT),
        ("GRID", (0, 0), (-1, -1), 0.45, _BORDER),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 6 if compact else 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6 if compact else 7),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, _LIGHT]),
    ]))
    return table


def _draw_page(canvas_obj: canvas.Canvas, document, run_id: int) -> None:
    """Add restrained headers and page numbers without drawing over report content."""
    page = canvas_obj.getPageNumber()
    canvas_obj.saveState()
    canvas_obj.setStrokeColor(_BORDER)
    canvas_obj.setLineWidth(0.6)
    canvas_obj.line(42, _PAGE_HEIGHT - 34, _PAGE_WIDTH - 42, _PAGE_HEIGHT - 34)
    canvas_obj.setFont("Helvetica", 8)
    canvas_obj.setFillColor(_MUTED)
    canvas_obj.drawString(42, _PAGE_HEIGHT - 27, f"{SYSTEM_NAME}  |  Saved simulation run {run_id}")
    canvas_obj.setStrokeColor(_BORDER)
    canvas_obj.setLineWidth(0.6)
    canvas_obj.line(42, 35, _PAGE_WIDTH - 42, 35)
    canvas_obj.setFont("Helvetica", 8)
    canvas_obj.setFillColor(_MUTED)
    canvas_obj.drawString(42, 22, "Generated from saved simulation data")
    canvas_obj.drawRightString(_PAGE_WIDTH - 42, 22, f"Page {page}")
    canvas_obj.restoreState()


def _chart_image(report: dict[str, Any], kind: str) -> tuple[Image, str]:
    """Draw report-only PNGs with Matplotlib; browser Plotly charts are untouched.

    Images are rendered at 220 dpi and then placed at a smaller physical size
    in the PDF, preserving crisp text and lines on print and high-density screens.
    """
    import matplotlib
    matplotlib.use("Agg", force=True)
    import matplotlib.dates as mdates
    import matplotlib.pyplot as plt

    steps = report["steps"]
    times = pd.to_datetime(steps["step_time"], errors="raise")
    rc = {
        "font.family": "DejaVu Sans",
        "font.size": 12,
        "axes.labelsize": 13,
        "xtick.labelsize": 12,
        "ytick.labelsize": 12,
        "axes.labelcolor": "#334155",
        "axes.edgecolor": "#CBD5E1",
        "axes.titlecolor": TEXT,
        "xtick.color": "#475569",
        "ytick.color": "#475569",
        "grid.color": "#E2E8F0",
        "grid.linewidth": 0.7,
    }
    with plt.rc_context(rc):
        figure, axis = plt.subplots(
            figsize=(_CHART_WIDTH_PX / _CHART_DPI, _CHART_HEIGHT_PX / _CHART_DPI),
            dpi=_CHART_DPI,
        )
        try:
            if kind == "power":
                electrolyzer = steps["electrolyzer_mw"].to_numpy(dtype=float)
                curtailed = steps["curtailed_mwh"].to_numpy(dtype=float)
                available = steps["available_mw"].to_numpy(dtype=float)
                axis.fill_between(
                    times, 0, electrolyzer, color=_CHART_COLORS["electrolyzer"],
                    alpha=0.8, linewidth=0, label="Electrolyzer (MW)",
                )
                axis.fill_between(
                    times, electrolyzer, electrolyzer + curtailed,
                    color=_CHART_COLORS["curtailed"], alpha=0.32, linewidth=0,
                    label="Curtailed (MWh per 1 h step)",
                )
                axis.plot(times, available, color=_CHART_COLORS["available"],
                          linewidth=1.7, linestyle=":", label="Available renewable (MW)")
                axis.set_ylabel("Power (MW); curtailed energy (MWh/step)")
                caption = ("Available and electrolyzer power use MW. Curtailed energy is MWh "
                           "for each 1-hour step; colours match the application.")
            elif kind == "storage":
                run = report["run"]
                capacity = float(run["storage_capacity_kg"])
                minimum = float(run["min_storage_kg"])
                level = steps["storage_level_kg"].to_numpy(dtype=float)
                axis.fill_between(times, 0, level, color=_CHART_COLORS["storage"],
                                  alpha=0.10, linewidth=0)
                axis.plot(times, level, color=_CHART_COLORS["storage"], linewidth=2.2,
                          label="Stored hydrogen (kg)")
                axis.axhline(capacity, color=_CHART_COLORS["reference"], linestyle="--",
                             linewidth=1.2, label=f"Capacity ({capacity:,.0f} kg)")
                axis.axhline(minimum, color=_CHART_COLORS["reference"], linestyle=":",
                             linewidth=1.2, label=f"Minimum reserve ({minimum:,.0f} kg)")
                axis.set_ylabel("Stored hydrogen (kg)")
                axis.set_ylim(bottom=0)
                caption = ("Saved post-demand hydrogen level, configured capacity and minimum "
                           "reserve; timestamps are NASA local solar time (LST).")
            else:
                raise ValueError(f"Unsupported report chart: {kind}")

            axis.set_xlabel("Local solar time (LST)", labelpad=10)
            axis.xaxis.label.set_size(13)
            axis.yaxis.label.set_size(13)
            axis.tick_params(axis="both", labelsize=12)
            axis.xaxis.set_major_locator(mdates.AutoDateLocator(minticks=5, maxticks=8))
            axis.xaxis.set_major_formatter(mdates.DateFormatter("%d %b\n%H:%M"))
            axis.set_xlim(times.iloc[0], times.iloc[-1])
            axis.grid(axis="y", alpha=0.85)
            axis.set_axisbelow(True)
            axis.spines["top"].set_visible(False)
            axis.spines["right"].set_visible(False)
            handles, labels = axis.get_legend_handles_labels()
            figure.legend(handles, labels, loc="upper center", bbox_to_anchor=(0.55, 0.91),
                          ncol=3, frameon=False, fontsize=10.5)
            figure.subplots_adjust(left=0.12, right=0.98, bottom=0.18, top=0.83)
            buffer = BytesIO()
            figure.savefig(buffer, format="png", dpi=_CHART_DPI, facecolor="white")
            image_bytes = buffer.getvalue()
        finally:
            plt.close(figure)
    image = Image(BytesIO(image_bytes), width=7.08 * inch, height=4.2 * inch,
                  kind="proportional")
    image.hAlign = "CENTER"
    return image, caption


def _automatic_summary(report: dict[str, Any]) -> str:
    """Summarize saved run KPIs at the top of page two using report precision."""
    kpis = report["kpis"]
    recommendation_count = len(report.get("recommendations") or [])
    suffix = "recommendation" if recommendation_count == 1 else "recommendations"
    return (
        f"Saved run summary: {display_value(kpis['total_h2_kg'], 1)} kg hydrogen produced; "
        f"{display_value(kpis['utilization_pct'], 1)}% electrolyzer utilisation; "
        f"{display_value(kpis['unmet_demand_kg'], 1)} kg unmet demand; "
        f"{display_value(kpis['curtailed_mwh'], 1)} MWh curtailed "
        f"({display_value(kpis['curtailment_pct'], 1)}%); "
        f"{recommendation_count} {suffix} triggered."
    )


def _pdf_bytes(report: dict[str, Any]) -> bytes:
    """Build a paginated PDF cover, data tables, recommendations and sharp charts."""
    output = BytesIO()
    run = report["run"]
    run_id = int(run["run_id"])
    doc = SimpleDocTemplate(
        output, pagesize=A4, rightMargin=42, leftMargin=42, topMargin=48, bottomMargin=48,
        title=f"{SYSTEM_NAME} - Simulation Run {run_id}",
        author=str(run.get("username", "")),
        subject=f"Saved simulation report for {run.get('scenario_name', '')}",
    )
    base = getSampleStyleSheet()
    cover_title = ParagraphStyle(
        "ReportCoverTitle", parent=base["Title"], fontName="Helvetica-Bold",
        fontSize=25, leading=31, textColor=_TEXT, alignment=TA_LEFT, spaceAfter=8,
    )
    subtitle = ParagraphStyle(
        "ReportCoverSubtitle", parent=base["Normal"], fontName="Helvetica",
        fontSize=11, leading=16, textColor=_MUTED, alignment=TA_LEFT,
    )
    section = ParagraphStyle(
        "ReportSection", parent=base["Heading2"], fontName="Helvetica-Bold",
        fontSize=14, leading=18, textColor=_TEXT, spaceBefore=8, spaceAfter=9,
        keepWithNext=True,
    )
    note = ParagraphStyle(
        "ReportNote", parent=base["Normal"], fontName="Helvetica",
        fontSize=8, leading=11, textColor=_MUTED, spaceBefore=5,
    )
    summary = ParagraphStyle(
        "ReportSummary", parent=base["BodyText"], fontName="Helvetica",
        fontSize=9.5, leading=13, textColor=_TEXT, backColor=_LIGHT,
        borderColor=_BORDER, borderWidth=0.5, borderPadding=8, spaceAfter=10,
    )
    cell = ParagraphStyle("ReportCell", parent=base["BodyText"], fontName="Helvetica",
                          fontSize=8.5, leading=11, textColor=_TEXT)
    message = ParagraphStyle("ReportMessage", parent=cell, alignment=TA_LEFT)
    label = ParagraphStyle("ReportLabel", parent=cell, fontName="Helvetica-Bold")

    story: list[Any] = [
        Spacer(1, 0.62 * inch),
        Paragraph("GREEN HYDROGEN PLANNER", ParagraphStyle(
            "ReportBrand", parent=base["Normal"], fontName="Helvetica-Bold",
            fontSize=9, leading=12, textColor=_TEAL, spaceAfter=16)),
        Paragraph("Simulation report", cover_title),
        Paragraph(_REPORT_SUBTITLE, subtitle),
        Spacer(1, 0.3 * inch),
    ]
    cover_rows = [[_paragraph("Report detail", label), _paragraph("Saved value", label)]]
    cover_rows.extend([[_paragraph(key, cell), _paragraph(value, cell)]
                       for key, value in _run_details(report)[1:]])
    cover_table = _styled_table(cover_rows, [1.65 * inch, 5.4 * inch])
    cover_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#ECFDF5")),
        ("TEXTCOLOR", (0, 0), (-1, 0), _TEAL),
        ("LINEBEFORE", (0, 0), (0, -1), 3, _TEAL),
        ("LEFTPADDING", (0, 0), (0, -1), 11),
    ]))
    story.extend([
        cover_table,
        Spacer(1, 0.22 * inch),
        Paragraph("Report period uses NASA local solar time (LST). The run timestamp is UTC.",
                  note),
        PageBreak(),
        _paragraph(_automatic_summary(report), summary),
        Paragraph("Saved scenario and results", section),
    ])

    input_rows = [[_paragraph("Scenario input", label), _paragraph("Saved value", label),
                   _paragraph("Unit", label)]]
    input_rows.extend([[_paragraph(name, cell), _paragraph(value, cell), _paragraph(unit or "—", cell)]
                       for name, value, unit in _input_rows(run)])
    story.extend([
        _styled_table(input_rows, [1.7 * inch, 4.35 * inch, 0.95 * inch], compact=True),
        Spacer(1, 0.2 * inch),
        Paragraph("Key performance indicators", section),
    ])
    kpi_rows = [[_paragraph("Measure", label), _paragraph("Saved value", label),
                 _paragraph("Unit", label)]]
    kpi_rows.extend([[_paragraph(name, cell), _paragraph(value, cell), _paragraph(unit, cell)]
                     for name, value, unit in _kpi_rows(report)])
    story.extend([
        _styled_table(kpi_rows, [2.2 * inch, 2.4 * inch, 2.4 * inch], compact=True),
        Spacer(1, 0.18 * inch),
        Paragraph("Recommendations", section),
    ])
    rec_rows = [[_paragraph("Priority", label), _paragraph("Rule", label),
                 _paragraph("Recommendation", label)]]
    if report["recommendations"]:
        for recommendation in report["recommendations"]:
            priority = str(recommendation.get("priority", "")).lower()
            rec_rows.append([
                _paragraph(str(recommendation.get("priority", "—")).title(), cell),
                _paragraph(recommendation.get("category", ""), cell),
                _paragraph(recommendation.get("message", ""), message),
            ])
    else:
        rec_rows.append([
            _paragraph("—", cell), _paragraph("Within thresholds", cell),
            _paragraph("The scenario operates within all configured thresholds.", message),
        ])
    rec_table = _styled_table(rec_rows, [0.9 * inch, 1.45 * inch, 4.65 * inch], compact=True)
    for row_index, recommendation in enumerate(report["recommendations"], start=1):
        priority = str(recommendation.get("priority", "")).lower()
        if priority in _PALETTE:
            rec_table.setStyle(TableStyle([
                ("TEXTCOLOR", (0, row_index), (0, row_index), _PALETTE[priority]),
                ("FONTNAME", (0, row_index), (0, row_index), "Helvetica-Bold"),
            ]))
    story.extend([
        rec_table,
        Spacer(1, 0.12 * inch),
        Paragraph("All values are shown with the same precision as the Simulation page. "
                  "Hourly timestamps are LST; the run timestamp above is UTC.", note),
        PageBreak(),
        Paragraph("Power flow", section),
    ])
    power, power_caption = _chart_image(report, "power")
    story.extend([
        power,
        Spacer(1, 0.08 * inch),
        Paragraph(escape(power_caption), note),
        Spacer(1, 0.04 * inch),
        Paragraph("Hydrogen storage level", section),
    ])
    storage, storage_caption = _chart_image(report, "storage")
    story.extend([
        storage,
        Spacer(1, 0.08 * inch),
        Paragraph(escape(storage_caption), note),
    ])

    doc.build(story, onFirstPage=lambda c, d: _draw_page(c, d, run_id),
              onLaterPages=lambda c, d: _draw_page(c, d, run_id))
    return output.getvalue()


class ReportGenerator:
    """Load an authorized saved run and render CSV or PDF without changing it."""

    def __init__(self, database: DatabaseManager) -> None:
        self._simulations = SimulationEngine(database)

    def available_runs(self, user_id: int) -> list[dict[str, Any]]:
        return self._simulations.history(user_id)

    def saved_run(self, run_id: int, user_id: int) -> dict[str, Any]:
        return self._simulations.report(run_id, user_id)

    @staticmethod
    def to_csv(report: dict[str, Any]) -> bytes:
        return _csv_bytes(report)

    @staticmethod
    def to_pdf(report: dict[str, Any]) -> bytes:
        return _pdf_bytes(report)

    @staticmethod
    def filename(report: dict[str, Any], extension: str) -> str:
        if extension not in {"csv", "pdf"}:
            raise ValueError("Report format must be CSV or PDF.")
        location = re.sub(r"[^a-z0-9]+", "-", str(report["run"]["location_name"]).lower()).strip("-")
        return f"{location or 'site'}_simulation_run_{int(report['run']['run_id'])}.{extension}"
