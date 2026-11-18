"""Planner and administrator simulation shell."""
from src.access import require_page
from src.dashboard import Dashboard
from src.db import DatabaseManager

user = require_page("simulation")
Dashboard(DatabaseManager(), user).show_placeholder("Simulation", 4)
