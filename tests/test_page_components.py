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
