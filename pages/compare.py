"""Thin protected entry point; presentation lives in src/ui/simulation_pages.py."""
from src.access import require_page
from src.db import DatabaseManager
from src.ui.simulation_pages import render_compare_page

user = require_page("compare")
render_compare_page(DatabaseManager(), user)
