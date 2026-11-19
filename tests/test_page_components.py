"""Streamlit component checks using only temporary test databases."""
from datetime import datetime, timezone
from pathlib import Path
import pytest
from streamlit.testing.v1 import AppTest
from src.db import DatabaseManager
from src.config import ROOT


@pytest.fixture
def isolated_app(database, monkeypatch):
    """Redirect no-argument app database construction into the test fixture."""
    original = DatabaseManager.__init__
    def initialize(self, db_path=None):
        original(self, db_path if db_path is not None else database.db_path)
    monkeypatch.setattr(DatabaseManager, "__init__", initialize)
    return database


def test_login_component_and_generic_error(isolated_app):
    app = AppTest.from_file(ROOT / "app.py", default_timeout=15).run()
    assert not app.exception
    assert [t.label for t in app.text_input] == ["Username", "Password"]
    assert len(app.sidebar) == 0
    app.text_input[0].set_value("viewer")
    app.text_input[1].set_value("incorrect")
    app.button[0].click().run()
    assert not app.exception
    assert any(e.value == "Invalid username or password" for e in app.error)


@pytest.mark.parametrize("page", ["import", "training", "forecast", "simulation", "compare", "settings"])
def test_tc13_direct_page_component_denies_viewer(isolated_app, page):
    app = AppTest.from_file(ROOT / f"pages/{page}.py", default_timeout=15)
    app.session_state["user_id"] = 3
    app.session_state["last_activity"] = datetime.now(timezone.utc).isoformat()
    app.run()
    assert not app.exception
    assert any(e.value == "Access denied" for e in app.error)


@pytest.mark.parametrize("page", ["dashboard", "history", "reports"])
def test_viewer_allowed_page_components(isolated_app, page):
    app = AppTest.from_file(ROOT / f"pages/{page}.py", default_timeout=15)
    app.session_state["user_id"] = 3
    app.session_state["last_activity"] = datetime.now(timezone.utc).isoformat()
    app.run()
    assert not app.exception
    assert not app.error


def test_authenticated_app_shell(isolated_app):
    app = AppTest.from_file(ROOT / "app.py", default_timeout=15)
    app.session_state["user_id"] = 1
    app.session_state["last_activity"] = datetime.now(timezone.utc).isoformat()
    app.run()
    assert not app.exception
    assert not app.error
    assert any("No forecasts" in m.value for m in app.markdown)


def test_pages_all_enforce_boundary():
    for page in Path("pages").glob("*.py"):
        assert "require_page(" in page.read_text()


def _import_app(content: bytes, monkeypatch):
    """Inject upload bytes at the widget boundary; all services still run."""
    import io
    import streamlit as st
    upload = io.BytesIO(content)
    upload.name = "component.csv"
    monkeypatch.setattr(st, "file_uploader", lambda *args, **kwargs: upload)
    app = AppTest.from_file(ROOT / "pages/import.py", default_timeout=15)
    app.session_state["user_id"] = 1
    app.session_state["last_activity"] = datetime.now(timezone.utc).isoformat()
    return app.run()


def test_tc15_import_preview_consent_commit_and_rerun(isolated_app, monkeypatch):
    raw = (b"time,solar_irradiance,wind_speed,temperature,humidity\n"
           b"2023-01-01T00:00:00,0,6,25,50\n"
           b"2023-01-01T01:00:00,-999,6,25,50\n"
           b"2023-01-01T02:00:00,200,6,25,50\n")
    app = _import_app(raw, monkeypatch)
    assert not app.exception and not app.error
    assert not isolated_app.query("SELECT * FROM WEATHER_DATA")
    assert app.button[0].disabled
    app.checkbox[0].check().run()
    assert not app.button[0].disabled
    app.button[0].click().run()
    assert not app.exception and not app.error
    assert any("3 new rows inserted" in item.value for item in app.success)
    assert any("This upload has been imported" in item.value for item in app.info)
    assert len(isolated_app.query("SELECT * FROM WEATHER_DATA")) == 3
    app.run()
    assert len(isolated_app.query("SELECT * FROM WEATHER_DATA")) == 3
    assert not app.checkbox
    app.button[0].click().run()  # deliberate reimport, not implicit rerun
    assert app.button[0].disabled
    app.checkbox[0].check().run()
    app.button[0].click().run()
    assert any("0 new rows inserted" in item.value and "3 existing timestamps skipped" in item.value for item in app.success)


def test_import_location_change_invalidates_consent_even_when_switching_back(isolated_app, monkeypatch):
    isolated_app.execute("INSERT INTO LOCATION(name,latitude,longitude) VALUES (?,?,?)", ("Second", 20, 58))
    raw = (b"time,solar_irradiance,wind_speed,temperature,humidity\n"
           b"2023-01-01T00:00:00,0,6,25,50\n"
           b"2023-01-01T02:00:00,200,6,25,50\n")
    app = _import_app(raw, monkeypatch)
    app.checkbox[0].check().run()
    assert not app.button[0].disabled
    app.selectbox[0].select(2).run()
    assert not app.checkbox[0].value and app.button[0].disabled
    app.selectbox[0].select(1).run()
    assert not app.checkbox[0].value and app.button[0].disabled
    assert not isolated_app.query("SELECT * FROM WEATHER_DATA")


def test_import_upload_change_invalidates_consent(isolated_app, monkeypatch):
    import io
    import streamlit as st
    raw = (b"time,solar_irradiance,wind_speed,temperature,humidity\n"
           b"2023-01-01T00:00:00,0,6,25,50\n"
           b"2023-01-01T02:00:00,200,6,25,50\n")
    app = _import_app(raw, monkeypatch)
    app.checkbox[0].check().run()
    changed = io.BytesIO(raw.replace(b",200,", b",300,"))
    changed.name = "changed.csv"
    monkeypatch.setattr(st, "file_uploader", lambda *args, **kwargs: changed)
    app.run()
    assert not app.checkbox[0].value and app.button[0].disabled
    assert not isolated_app.query("SELECT * FROM WEATHER_DATA")


def test_import_invalid_file_has_feedback_and_no_write(isolated_app, monkeypatch):
    app = _import_app(b"time,wind_speed\n2023-01-01T00:00,5\n", monkeypatch)
    assert not app.exception
    assert any("Missing required columns" in item.value for item in app.error)
    assert not isolated_app.query("SELECT * FROM WEATHER_DATA")


def test_empty_dashboard_displays_no_sentinels(isolated_app):
    app = AppTest.from_file(ROOT / "app.py", default_timeout=15)
    app.session_state["user_id"] = 1
    app.session_state["last_activity"] = datetime.now(timezone.utc).isoformat()
    app.run()
    values = " ".join(item.value for item in app.markdown)
    assert 'class="val">—' in values
    assert not any(f'class="val">{value}' in values for value in ["None", "NaN", "NaT", "True", "False"])
