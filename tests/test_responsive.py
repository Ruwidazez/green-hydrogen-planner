"""Presentation regressions: KPI wrapping, column reflow, chart spacing and colours."""
import pandas as pd
import plotly.graph_objects as go

from src.ui import theme
from src.ui.model_pages import actual_vs_predicted_figure, forecast_figures, rmse_figure
from src.ui.simulation_pages import _FIELDS, _format_input
from src.ui.simulation_charts import power_flow_figure


def _metrics(order):
    rows = {"Random Forest": (.081, .9), "Linear Regression": (.094, .8)}
    return pd.DataFrame([{"target": t, "algorithm": a, "rmse": rows[a][0], "r2_score": rows[a][1]}
                         for a in order for t in ("solar_cf", "wind_cf")])


def test_kpi_value_and_unit_have_no_clipping_or_internal_scroll():
    html = theme.kpi_html("Electrolyser capacity", "1,234,567.89", "MWh")
    assert 'class="val">1,234,567.89\u2060<span class="unit">MWh</span>' in html
    css = theme._CSS
    kpi_val = css[css.index(".ghp-kpi .val {{") if ".ghp-kpi .val {{" in css else css.index(".ghp-kpi .val {"):]
    block = kpi_val[:kpi_val.index("}")]
    assert "overflow-x:auto" not in block and "ellipsis" not in block
    assert "overflow:visible" in block
    unit = css[css.index(".ghp-kpi .unit {"):]
    assert "white-space:nowrap" in unit[:unit.index("}")]


def test_labels_wrap_only_between_words():
    lbl = theme._CSS[theme._CSS.index(".ghp-kpi .lbl {"):]
    lbl = lbl[:lbl.index("}")]
    assert "word-break:normal" in lbl and "overflow-wrap:normal" in lbl and "hyphens:none" in lbl
    assert "break-all" not in theme._CSS and "anywhere" not in theme._CSS


def test_dates_stay_single_line():
    html = theme.kpi_html("Latest record · LST", "31 Dec 2024, 23:00 LST")
    assert 'class="val ghp-date"' in html
    date = theme._CSS[theme._CSS.index(".ghp-kpi .val.ghp-date {"):]
    assert "white-space:nowrap" in date[:date.index("}")]


def test_columns_reflow_and_buttons_keep_full_labels():
    css = theme._CSS
    assert '[data-testid="stHorizontalBlock"] { flex-wrap:wrap;' in css
    assert "min-width:min(100%, 15rem)" in css
    assert "min-height:44px" in css
    btn = css[css.index(".stButton > button p"):]
    assert "text-overflow:clip" in btn[:btn.index("}")]


def test_numeric_fields_and_values_disable_locale_digit_substitution():
    css = theme._CSS
    assert 'font-feature-settings: "locl" 0' in css
    assert "font-variant-numeric: lining-nums tabular-nums" in css
    assert '[data-testid="stNumberInput"] input' in css
    assert "direction:ltr; unicode-bidi:isolate" in css


def test_rmse_colours_keyed_by_algorithm_name_not_position():
    for order in (["Random Forest", "Linear Regression"], ["Linear Regression", "Random Forest"]):
        fig = rmse_figure(_metrics(order))
        colours = {t.name: t.marker.color for t in fig.data}
        assert colours == {"Random Forest": "#0F766E", "Linear Regression": "#94A3B8"}
        assert all(t.cliponaxis is False for t in fig.data)
        assert fig.layout.yaxis.range[1] > .094 * 1.2


def _assert_legend_band(fig):
    assert fig.layout.title.yref == "container" and fig.layout.title.yanchor == "top"
    assert fig.layout.legend.yanchor == "bottom" and fig.layout.legend.y > 1
    assert fig.layout.margin.t >= theme.CHART_TOP_LEGEND


def test_shared_title_and_legend_spacing_on_overridden_charts():
    _assert_legend_band(rmse_figure(_metrics(["Random Forest", "Linear Regression"])))
    times = pd.date_range("2024-01-01", periods=4, freq="h")
    diag = {"solar_cf": {"times": list(times), "actual": [0, .2, .4, .1],
                         "predictions": {"Linear Regression": [0, .1, .3, .1],
                                         "Random Forest": [0, .2, .4, .1]}}}
    avp = actual_vs_predicted_figure(diag, "solar_cf")
    _assert_legend_band(avp)
    colours = {t.name: t.line.color for t in avp.data}
    assert colours["Predicted · Random Forest"] == "#0F766E"
    assert colours["Predicted · Linear Regression"] == "#94A3B8"
    data = pd.DataFrame({"forecast_time": times, "solar_cf": .5, "wind_cf": .3,
                         "available_mw": 10.0, "h2_kg": 100.0})
    power, hydrogen = forecast_figures(data, 10, 10)
    _assert_legend_band(power)
    assert hydrogen.layout.showlegend is False and hydrogen.layout.margin.t == theme.CHART_TOP_PLAIN


def test_template_reserves_legend_band():
    theme._register_plotly_template()
    import plotly.io as pio
    assert pio.templates[theme.PLOTLY_TEMPLATE_NAME].layout.margin.t == theme.CHART_TOP_LEGEND
    assert theme.CHART_TOP_LEGEND < 158 and theme.CHART_TOP_PLAIN < 112
    assert isinstance(theme.chart_layout(go.Figure(), "T", "x", "y"), go.Figure)


def test_long_chart_titles_wrap_before_phone_edge_and_toolbar_is_hidden():
    fig = theme.chart_layout(go.Figure(), "Hourly hydrogen production · without storage constraints", "LST", "kg")
    assert "<br>" in fig.layout.title.text
    assert max(map(len, fig.layout.title.text.split("<br>"))) <= 40
    assert ".js-plotly-plot .modebar { display:none !important; }" in theme._CSS
    assert "grid-template-columns:repeat(auto-fit,minmax(min(100%,17rem),1fr))" in theme._CSS
    assert "margin-bottom:1.5rem" in theme._CSS


def test_simulation_inputs_use_grouped_western_digits_and_two_decimals():
    assert _format_input("storage", 20000) == "20,000.00"
    assert _format_input("demand", 8000) == "8,000.00"
    assert all(_FIELDS[key][4] == ",.2f" for key in _FIELDS)


def test_simulation_and_forecast_chart_titles_are_compact():
    times = pd.date_range("2024-01-01", periods=4, freq="h")
    steps = pd.DataFrame({
        "step_time": times,
        "electrolyzer_mw": [5, 6, 5, 4],
        "curtailed_mwh": [1, 0, 2, 1],
        "available_mw": [6, 6, 7, 5],
        "storage_level_kg": [100, 110, 120, 115],
    })
    assert "<br>" not in power_flow_figure(steps).layout.title.text
    data = pd.DataFrame({"forecast_time": times, "solar_cf": .5, "wind_cf": .3,
                         "available_mw": 10.0, "h2_kg": 100.0})
    _, hydrogen = forecast_figures(data, 10, 10)
    assert "<br>" not in hydrogen.layout.title.text
    assert hydrogen.layout.margin.t == theme.CHART_TOP_PLAIN
