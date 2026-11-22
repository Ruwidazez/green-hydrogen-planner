"""Administrator weather import presentation. All validation/cleaning lives in DataManager."""
from __future__ import annotations

import html
import logging

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.data_manager import DataManager
from src.ui.formatting import display_table, display_value, friendly_datetime
from src.ui.theme import PLOTLY_TEMPLATE_NAME, empty_state, kpi_card, page_header

SOLAR = "#F59E0B"
WIND = "#0EA5E9"
_LABELS = {
    "solar_irradiance": ("Solar irradiance", "W/m²"),
    "wind_speed": ("Wind speed (50 m)", "m/s"),
    "temperature": ("Temperature", "°C"),
    "humidity": ("Relative humidity", "%"),
}
_DONE = "import_completed"      # {upload key: commit result}
_ACTIVE = "import_active_key"   # key of the upload/location pair currently displayed


def _locations(database) -> list:
    return database.query("SELECT location_id, name, latitude, longitude FROM LOCATION ORDER BY name")


def _reset_consent_if_changed(key: str) -> None:
    """Any change of upload bytes or location discards every prior consent, even when switching back."""
    if st.session_state.get(_ACTIVE) != key:
        for name in [k for k in st.session_state.keys() if str(k).startswith("import_consent_")]:
            del st.session_state[name]
        st.session_state[_ACTIVE] = key


def _section(title: str, note: str = "") -> None:
    note_html = f"<span style='color:#64748B;font-size:.85rem;margin-left:.5rem'>{html.escape(note)}</span>" if note else ""
    st.markdown(f"<h4 style='margin:1.25rem 0 .5rem'>{html.escape(title)}{note_html}</h4>", unsafe_allow_html=True)


def _ts(value) -> str:
    return friendly_datetime(value)


def _counts(stats: dict) -> None:
    _section("Cleaning summary", "before → after")
    rows = [
        ("Input rows", stats.get("input_rows"), "rows read from the CSV"),
        ("Duplicate timestamps removed", stats.get("duplicates_removed"), "first occurrence kept"),
        ("Unique timestamps", stats.get("unique_rows"), "after de-duplication"),
        ("Hourly grid", stats.get("hourly_rows"), "every elapsed hour, first to last timestamp"),
        ("Missing hours added", stats.get("missing_hours_added"), "absent timestamps inserted as gaps"),
        ("Cells interpolated", stats.get("filled_cells"), "bounded gaps of 3 hours or fewer"),
        ("Hours dropped", stats.get("dropped_hours"), "longer, leading or trailing gaps"),
        ("Cleaned rows", stats.get("cleaned_rows"), "ready to import"),
    ]
    frame = pd.DataFrame(rows, columns=["Step", "Count", "Meaning"])
    st.dataframe(display_table(frame, 0), hide_index=True, use_container_width=True)


def _missing(stats: dict) -> None:
    _section("Missing data by column")
    st.caption(
        f"Percent of the {display_value(stats.get('hourly_rows'))} hours on the de-duplicated hourly grid "
        "that were empty, NASA fill (-999) or absent timestamps, measured before interpolation. "
        "Above 20% in any column requires explicit confirmation."
    )
    cols = st.columns(4)
    for col, (name, (label, _unit)) in zip(cols, _LABELS.items()):
        pct = stats.get("missing_percent", {}).get(name)
        high = pct is not None and pct > 20
        with col:
            kpi_card(label, display_value(pct, 1), "% missing",
                     delta="Exceeds 20% threshold" if high else None,
                     color="#EF4444" if high else "#10B981")


def _means(means: dict) -> None:
    _section("Mean values", "cleaned rows")
    cols = st.columns(4)
    colors = [SOLAR, WIND, "#334155", "#6366F1"]
    for col, color, (name, (label, unit)) in zip(cols, colors, _LABELS.items()):
        with col:
            kpi_card(label, display_value(means.get(name), 2), unit, color=color)


def _charts(data: pd.DataFrame, stats: dict) -> None:
    _section("Weather time series", "LST · dropped hours shown as breaks")
    frame = data.copy()
    frame["record_time"] = pd.to_datetime(frame["record_time"])
    grid = pd.date_range(stats["source_start"], stats["source_end"], freq="h", name="record_time")
    frame = frame.set_index("record_time").reindex(grid)
    for name, color, title in [("solar_irradiance", SOLAR, "Solar irradiance"),
                               ("wind_speed", WIND, "Wind speed at 50 m")]:
        label, unit = _LABELS[name]
        fig = go.Figure(go.Scatter(x=frame.index, y=frame[name], mode="lines", name=f"{label} ({unit})",
                                   line=dict(color=color, width=1.2), connectgaps=False,
                                   hovertemplate=f"%{{x|%d %b %Y, %H:%M}} LST<br>%{{y:,.2f}} {unit}<extra></extra>"))
        fig.update_layout(template=f"plotly_white+{PLOTLY_TEMPLATE_NAME}", title=title, height=300,
                          xaxis_title="Local solar time (LST)", yaxis_title=f"{label} ({unit})",
                          showlegend=False, margin=dict(l=100, r=24, t=56, b=64))
        fig.update_xaxes(automargin=True, tickformat="%d %b %Y")
        fig.update_yaxes(automargin=True, title_standoff=20)
        st.plotly_chart(fig, use_container_width=True, config={"displaylogo": False})


def _preview_table(data: pd.DataFrame) -> None:
    _section("Cleaned data preview", f"first 200 of {display_value(len(data))} rows")
    shown = data.head(200).rename(columns={
        "record_time": "Time (LST)", "solar_irradiance": "Irradiance (W/m²)", "wind_speed": "Wind 50 m (m/s)",
        "temperature": "Temperature (°C)", "humidity": "Humidity (%)", "solar_cf": "Solar CF", "wind_cf": "Wind CF",
    })
    st.dataframe(display_table(shown, 3), hide_index=True, use_container_width=True, height=320)


def _import_controls(manager: DataManager, content: bytes, filename: str, location_id: int,
                     location_name: str, preview: dict) -> None:
    key = preview["key"]
    done = st.session_state.setdefault(_DONE, {})
    _section("Import")
    with st.container(border=True):
        if key in done:
            result = done[key]
            st.success(f"Imported into {location_name}: {display_value(result['inserted'])} new rows inserted, "
                       f"{display_value(result['skipped'])} existing timestamps skipped "
                       f"(of {display_value(result['cleaned_rows'])} cleaned rows).")
            if st.button("Import this file again", icon=":material/refresh:"):
                del done[key]
                st.rerun()
            st.caption("Re-importing never overwrites: existing location/timestamp rows are skipped.")
            return
        confirmation = None
        if preview["requires_confirmation"]:
            st.warning("At least one column is more than 20% missing. Dropped hours reduce coverage and "
                       "may bias later models. Confirm to import this exact file for this location.")
            if st.checkbox(f"I confirm importing {filename} into {location_name} despite the missing data.",
                           key=f"import_consent_{key}"):
                confirmation = key
        st.caption(f"{display_value(preview['stats'].get('cleaned_rows'))} cleaned rows will be written in "
                   "one transaction. Existing timestamps for this location are skipped.")
        blocked = preview["requires_confirmation"] and confirmation is None
        if st.button("Import weather data", type="primary", icon=":material/upload:", disabled=blocked):
            try:
                result = manager.commit(content, filename, location_id, confirmation_key=confirmation)
            except ValueError as exc:
                st.error(str(exc))
                return
            except Exception as exc:  # noqa: BLE001 - never expose database detail
                logging.getLogger("hydrogen.ui").error("Weather import failed (%s)", type(exc).__name__)
                st.error("The import failed and was rolled back. No rows were written. Please try again.")
                return
            done[key] = result
            st.rerun()


def render_import_page(database) -> None:
    """Location select → upload → preview (no writes) → explicit import."""
    page_header("Import Data", "Validate, clean and store hourly site weather in local solar time.", icon="CSV")
    try:
        locations = _locations(database)
    except Exception as exc:  # noqa: BLE001
        logging.getLogger("hydrogen.ui").error("Location query failed (%s)", type(exc).__name__)
        st.error("Stored locations could not be read. Check the database and try again.")
        if st.button("Retry", type="primary"):
            st.rerun()
        return
    if not locations:
        empty_state("No stored locations exist. Seed the database before importing weather data.")
        return

    options = {int(r["location_id"]): r for r in locations}
    left, right = st.columns([1, 1.6], gap="large")
    with left:
        location_id = st.selectbox(
            "Site location", list(options),
            format_func=lambda i: f"{options[i]['name']} ({display_value(options[i]['latitude'], 2)}, "
                                  f"{display_value(options[i]['longitude'], 2)})")
    with right:
        upload = st.file_uploader("Hourly weather CSV", type=["csv"], max_upload_size=20,
                                  help="NASA POWER hourly (ALLSKY_SFC_SW_DWN, WS50M, T2M, RH2M, LST) or a "
                                       "generic CSV with time, solar_irradiance, wind_speed, temperature, humidity.")
    if upload is None:
        st.session_state.pop(_ACTIVE, None)
        empty_state("Choose a site and upload a CSV to preview validation and cleaning. Nothing is written "
                    "until you press Import.")
        return

    content = upload.getvalue()
    manager = DataManager(database)
    _reset_consent_if_changed(DataManager.upload_key(content, location_id))
    try:
        with st.spinner("Validating and cleaning..."):
            preview = manager.preview(content, upload.name, location_id)
    except ValueError as exc:
        st.error(f"File rejected, nothing was written. {exc}")
        return
    except Exception as exc:  # noqa: BLE001
        logging.getLogger("hydrogen.ui").error("Weather preview failed (%s)", type(exc).__name__)
        st.error("The preview could not be produced. Please try again or contact the administrator.")
        return

    stats = preview["stats"]
    status = "This upload has been imported; see the saved result below." if preview["key"] in st.session_state.get(_DONE, {}) \
        else "Preview only; no rows have been written."
    st.info(f"Source coverage {_ts(stats['source_start'])} → {_ts(stats['source_end'])} "
            f"(NASA local solar time). {status}",
            icon=":material/schedule:")
    data = preview["data"]
    st.caption(f"Cleaned coverage {_ts(data['record_time'].iloc[0])} → "
               f"{_ts(data['record_time'].iloc[-1])}. Timestamps retain their original local solar hour.")
    c1, c2, c3 = st.columns(3)
    with c1:
        kpi_card("Input rows", display_value(stats.get("input_rows")), "rows", color="#334155")
    with c2:
        kpi_card("Cleaned rows", display_value(stats.get("cleaned_rows")), "rows", color="#10B981")
    with c3:
        kpi_card("Hours dropped", display_value(stats.get("dropped_hours")), "hours", color="#EF4444")

    _missing(stats)
    _means(preview["means"])
    _charts(preview["data"], stats)
    _counts(stats)
    _preview_table(preview["data"])
    _import_controls(manager, content, upload.name, location_id, str(options[location_id]["name"]), preview)
