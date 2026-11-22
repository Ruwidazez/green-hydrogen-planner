"""Administrator-only System Settings page."""
from src.access import require_page
from src.db import DatabaseManager
from src.ui.settings_pages import render_settings_page

user = require_page("settings")
render_settings_page(DatabaseManager(), user)
