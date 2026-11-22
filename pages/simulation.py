"""Thin protected entry point; presentation lives in src/ui/simulation_pages.py."""
from src.access import require_page
from src.db import DatabaseManager
from src.ui.simulation_pages import render_simulation_page

user = require_page("simulation")
render_simulation_page(DatabaseManager(), user)
