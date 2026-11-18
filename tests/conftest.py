"""Fixtures never connect to data/app.db."""
import pytest
from database.seed import seed
from src.db import DatabaseManager


@pytest.fixture
def database(tmp_path):
    """Provide a fresh, seeded database isolated from development data."""
    database = DatabaseManager(tmp_path / "test.db")
    seed(database)
    return database
