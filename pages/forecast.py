"""Planner and administrator forecast."""
from src.access import require_page
from src.db import DatabaseManager
from src.ui.model_pages import render_forecast_page

user = require_page("forecast")
render_forecast_page(DatabaseManager(), user)
