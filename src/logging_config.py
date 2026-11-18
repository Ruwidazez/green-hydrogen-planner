"""Rotating diagnostics without credential or user-input logging."""
import logging
from logging.handlers import RotatingFileHandler
from src.config import LOG_DIR


def configure_logging() -> logging.Logger:
    """Create the application-only rotating log once per process."""
    logger = logging.getLogger("hydrogen")
    if not logger.handlers:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(LOG_DIR / "app.log", maxBytes=1_000_000, backupCount=3)
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger
