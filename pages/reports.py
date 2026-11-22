"""Thin protected entry point; presentation lives in src/ui/report_pages.py."""
from src.access import require_page
from src.db import DatabaseManager
from src.ui.report_pages import render_reports_page

user = require_page("reports")
render_reports_page(DatabaseManager(), user)
