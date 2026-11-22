"""Thin protected entry point; presentation lives in src/ui/simulation_pages.py."""
from src.access import require_page
from src.db import DatabaseManager
from src.ui.simulation_pages import render_history_page

user = require_page("history")
render_history_page(DatabaseManager(), user)
